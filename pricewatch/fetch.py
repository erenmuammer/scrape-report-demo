"""Polite HTTP: one request at a time per host, robots.txt respected, retries with backoff."""
from __future__ import annotations

import logging
import time
import urllib.robotparser
from dataclasses import dataclass, field
from urllib.parse import urlparse

import httpx

log = logging.getLogger("pricewatch.fetch")

USER_AGENT = "FernhillPriceWatch/1.0 (demo collector; contact via repo)"
RETRY_STATUS = {429, 500, 502, 503, 504}


@dataclass
class FetchStats:
    requests: int = 0
    retries: int = 0
    failures: int = 0
    waited_s: float = 0.0
    statuses: dict = field(default_factory=dict)


class FetchError(Exception):
    def __init__(self, url: str, reason: str):
        super().__init__(f"{reason} ({url})")
        self.url = url
        self.reason = reason


class PoliteClient:
    """Waits between requests to the same host, honours Crawl-delay and Retry-After,
    retries timeouts and 429/5xx a few times, and refuses URLs robots.txt disallows."""

    def __init__(self, min_interval: float = 1.0, max_attempts: int = 4, backoff: float = 1.5,
                 timeout: float = 20.0, sleep=time.sleep):
        self.min_interval = min_interval
        self.max_attempts = max_attempts
        self.backoff = backoff
        self.sleep = sleep
        self.client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=timeout, follow_redirects=True)
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self.stats = FetchStats()

    def close(self):
        self.client.close()

    # robots.txt ----------------------------------------------------------
    def _robots_for(self, url: str):
        u = urlparse(url)
        origin = f"{u.scheme}://{u.netloc}"
        if origin not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.client.get(origin + "/robots.txt")
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                else:
                    rp = None          # no robots.txt: nothing is disallowed
            except httpx.HTTPError:
                rp = None
            self._robots[origin] = rp
        return self._robots[origin]

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        return True if rp is None else rp.can_fetch(USER_AGENT, url)

    def _interval_for(self, url: str) -> float:
        rp = self._robots_for(url)
        delay = rp.crawl_delay(USER_AGENT) if rp else None
        return max(self.min_interval, float(delay or 0))

    def _wait_turn(self, url: str):
        host = urlparse(url).netloc
        gap = self._interval_for(url)
        last = self._last.get(host)
        if last is not None:
            wait = gap - (time.monotonic() - last)
            if wait > 0:
                self.stats.waited_s += wait
                self.sleep(wait)
        self._last[host] = time.monotonic()

    # requests ------------------------------------------------------------
    def get(self, url: str) -> httpx.Response:
        if not self.allowed(url):
            raise FetchError(url, "blocked by robots.txt")
        last_reason = ""
        for attempt in range(1, self.max_attempts + 1):
            self._wait_turn(url)
            self.stats.requests += 1
            try:
                r = self.client.get(url)
            except httpx.HTTPError as e:
                last_reason = f"{type(e).__name__}"
                r = None
            if r is not None:
                self.stats.statuses[r.status_code] = self.stats.statuses.get(r.status_code, 0) + 1
                if r.status_code < 400:
                    return r
                last_reason = f"HTTP {r.status_code}"
                if r.status_code not in RETRY_STATUS:
                    break
            if attempt < self.max_attempts:
                self.stats.retries += 1
                pause = self.backoff * (2 ** (attempt - 1))
                if r is not None and r.headers.get("Retry-After", "").isdigit():
                    pause = max(pause, float(r.headers["Retry-After"]))
                log.info("retry %s after %s, waiting %.1fs", url, last_reason, pause)
                self.stats.waited_s += pause
                self.sleep(pause)
        self.stats.failures += 1
        raise FetchError(url, f"{last_reason} after {attempt} attempts")
