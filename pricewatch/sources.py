"""Reads each source, page by page, with HTTP or with a browser."""
from __future__ import annotations

import logging
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from pricewatch.fetch import FetchError, PoliteClient
from pricewatch.parse import Issue, Item, parse_listing_page

log = logging.getLogger("pricewatch.sources")


@dataclass
class SourceResult:
    source: str
    method: str
    items: list[Item] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    pages_ok: int = 0
    pages_failed: int = 0
    requests: int = 0
    retries: int = 0
    duration_s: float = 0.0
    shop_round: int | None = None

    @property
    def complete(self) -> bool:
        """Every page was read and no selector broke. Only then can missing items count as removed."""
        return self.pages_failed == 0 and self.pages_ok > 0 and not any(i.kind == "selector" for i in self.issues)

    @property
    def status(self) -> str:
        if self.pages_ok == 0 or not self.items:
            return "failed"
        return "ok" if self.complete else "partial"


def load_env(path: Path) -> None:
    if path.exists():
        for line in path.read_text().splitlines():
            m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*(.*?)\s*$", line)
            if m and m.group(1) not in os.environ:
                os.environ[m.group(1)] = m.group(2).strip('"').strip("'")


def load_sources(path: Path) -> list[dict]:
    raw = path.read_text()
    raw = re.sub(r"\$\{([A-Z0-9_]+)\}", lambda m: os.environ.get(m.group(1), ""), raw)
    out = []
    for s in yaml.safe_load(raw)["sources"]:
        enabled = s.get("enabled", True)
        if enabled in ("", None, False, "false", "0", "no"):
            continue
        s.setdefault("match", True)
        s.setdefault("currency", "USD")
        out.append(s)
    return out


ROUND_RE = re.compile(r"<!-- build (\d+) -->")


def collect_http(src: dict, client: PoliteClient) -> SourceResult:
    res = SourceResult(src["id"], "http")
    t0 = time.monotonic()
    req0, ret0 = client.stats.requests, client.stats.retries
    url, seen = src["start_url"], set()
    client.min_interval = float(src.get("min_interval", 1.0))
    while url and res.pages_ok + res.pages_failed < src.get("max_pages", 50) and url not in seen:
        seen.add(url)
        try:
            r = client.get(url)
        except FetchError as e:
            res.pages_failed += 1
            res.issues.append(Issue("robots" if "robots" in e.reason else "http", e.reason, url))
            # a failed page ends the walk: we don't know the next link
            break
        page = parse_listing_page(r.text, url, src["selectors"])
        if res.shop_round is None and (m := ROUND_RE.search(r.text)):
            res.shop_round = int(m.group(1))
        res.items.extend(page.items)
        res.issues.extend(page.issues)
        res.pages_ok += 1
        url = page.next_url
    res.requests = client.stats.requests - req0
    res.retries = client.stats.retries - ret0
    res.duration_s = round(time.monotonic() - t0, 1)
    return res


def collect_browser(src: dict, client: PoliteClient) -> SourceResult:
    """Opens the page in headless Chromium, waits for the products to be drawn,
    reads them and presses Next until it is disabled."""
    from playwright.sync_api import sync_playwright, Error as PWError

    res = SourceResult(src["id"], "browser")
    t0 = time.monotonic()
    sel = src["selectors"]
    if not client.allowed(src["start_url"]):
        res.issues.append(Issue("robots", "blocked by robots.txt", src["start_url"]))
        res.pages_failed += 1
        return res
    with sync_playwright() as pw:
        # PLAYWRIGHT_EXECUTABLE or PLAYWRIGHT_CHANNEL (e.g. "chrome") point at a browser that is already installed
        browser = pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_EXECUTABLE") or None,
                                     channel=os.environ.get("PLAYWRIGHT_CHANNEL") or None)
        page = browser.new_page(user_agent=client.client.headers["User-Agent"])
        try:
            for attempt in range(3):
                try:
                    page.goto(src["start_url"], wait_until="domcontentloaded", timeout=30000)
                    res.requests += 1
                    break
                except PWError as e:
                    res.retries += 1
                    if attempt == 2:
                        raise
                    time.sleep(2 * (attempt + 1))
            n = 0
            while n < src.get("max_pages", 50):
                n += 1
                try:
                    page.wait_for_function(
                        "([card]) => !document.querySelector('#loading') && document.querySelectorAll(card).length > 0",
                        arg=[sel["card"]], timeout=15000)
                except PWError:
                    res.pages_failed += 1
                    res.issues.append(Issue("selector", f"card selector '{sel['card']}' matched nothing after 15 s", page.url))
                    break
                parsed = parse_listing_page(page.content(), page.url, sel)
                res.items.extend(parsed.items)
                res.issues.extend(parsed.issues)
                res.pages_ok += 1
                btn = page.query_selector(sel["next_button"])
                if btn is None:
                    res.issues.append(Issue("selector", f"next button '{sel['next_button']}' not found", page.url))
                    break
                if btn.is_disabled():
                    break
                first = page.eval_on_selector(sel["card"], "e => e.dataset.id || e.textContent")
                time.sleep(float(src.get("min_interval", 0.5)))
                btn.click()
                # wait until the grid shows a different first product
                page.wait_for_function(
                    "([card, first]) => { const e = document.querySelector(card); return e && (e.dataset.id || e.textContent) !== first; }",
                    arg=[sel["card"], first], timeout=15000)
            m = re.search(r"app\.js\?v=(\d+)", page.content())
            res.shop_round = int(m.group(1)) if m else None
        except PWError as e:
            res.pages_failed += 1
            res.issues.append(Issue("http", f"browser error: {str(e).splitlines()[0][:160]}", src["start_url"]))
        finally:
            browser.close()
    res.duration_s = round(time.monotonic() - t0, 1)
    return res


def collect(src: dict, client: PoliteClient) -> SourceResult:
    fn = collect_browser if src["method"] == "browser" else collect_http
    result = fn(src, client)
    # one listing shown twice (it happens on real shops) is kept once
    uniq = {}
    for it in result.items:
        uniq.setdefault(it.key, it)
    result.items = list(uniq.values())
    log.info("%s: %s, %d items, %d pages ok, %d failed, %d issues", src["id"], result.status,
             len(result.items), result.pages_ok, result.pages_failed, len(result.issues))
    return result
