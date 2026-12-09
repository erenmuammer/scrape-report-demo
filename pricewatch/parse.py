"""Turns shop pages into rows. Selectors come from sources.yaml, so a layout change
is fixed in config, and every page is checked so a broken selector gets reported."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup

PRICE_RE = re.compile(r"(\d[\d,]*(?:\.\d{1,2})?)")


@dataclass
class Item:
    key: str                     # the shop's own id for the listing
    name: str
    price_cents: int | None
    in_stock: bool | None
    stock_qty: int | None = None
    model: str | None = None
    url: str | None = None


@dataclass
class Issue:
    kind: str                    # selector, http, parse, robots
    detail: str
    url: str | None = None


@dataclass
class PageResult:
    items: list[Item] = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    next_url: str | None = None


def parse_price(text: str | None) -> int | None:
    if not text:
        return None
    m = PRICE_RE.search(text.replace("\xa0", " "))
    if not m:
        return None
    return round(float(m.group(1).replace(",", "")) * 100)


def parse_stock(text: str | None) -> tuple[bool | None, int | None]:
    """Understands the phrasing the three shops use.
    'In stock', 'Only 3 left', 'Out of stock', '12 in stock', 'Sold out', 'In Stock (12)', '7 available'."""
    if text is None:
        return None, None
    t = " ".join(text.lower().split())
    if not t:
        return None, None
    if any(w in t for w in ("out of stock", "sold out", "unavailable")):
        return False, 0
    m = re.search(r"(\d+)", t)
    qty = int(m.group(1)) if m else None
    if "stock" in t or "left" in t or "available" in t:
        return (qty is None or qty > 0), qty
    return None, None


MODEL_RE = re.compile(r"\b([A-Z]{2})-?(\d{4})\b")


def find_model(text: str | None) -> str | None:
    """Pulls a model code like HA-6000 or HA6000 out of a name, normalised to HA-6000."""
    if not text:
        return None
    m = MODEL_RE.search(text)
    return f"{m.group(1)}-{m.group(2)}" if m else None


def _text(el) -> str | None:
    return " ".join(el.get_text(" ").split()) if el is not None else None


def parse_listing_page(html: str, url: str, sel: dict, *, required=("name", "price", "stock")) -> PageResult:
    """Generic card parser used for Kettlewick and Copperlane.

    sel holds: card, key_attr, name, price, stock, next.
    A page with no cards, or cards where a required field is missing, produces an Issue
    naming the selector, instead of quietly returning fewer rows."""
    soup = BeautifulSoup(html, "lxml")
    res = PageResult()
    cards = soup.select(sel["card"])
    if not cards:
        res.issues.append(Issue("selector", f"card selector '{sel['card']}' matched nothing", url))
        return res
    missing = {f: 0 for f in required}
    for c in cards:
        name_el = c.select_one(sel["name"])
        name = (name_el.get(sel["name_attr"]) if name_el is not None and sel.get("name_attr") else _text(name_el))
        price_el = c.select_one(sel["price"])
        stock_el = c.select_one(sel["stock"]) if sel.get("stock") else None
        price = parse_price(_text(price_el))
        in_stock, qty = parse_stock(_text(stock_el))
        if not name:
            missing["name"] += 1
            continue
        if price is None:
            missing["price"] += 1
        if "stock" in missing and in_stock is None:
            missing["stock"] += 1
        key_el = c.select_one(sel["key_selector"]) if sel.get("key_selector") else c
        key = (key_el.get(sel.get("key_attr", "data-sku")) if key_el is not None else None) or name
        model_el = c.select_one(sel["model"]) if sel.get("model") else None
        model = find_model(_text(model_el)) or find_model(name)
        res.items.append(Item(key=key, name=name, price_cents=price, in_stock=in_stock, stock_qty=qty,
                              model=model, url=url))
    for f, n in missing.items():
        if n:
            res.issues.append(Issue("selector", f"{f} selector '{sel[f]}' matched nothing in {n} of {len(cards)} cards", url))
    nxt = soup.select_one(sel["next"]) if sel.get("next") else None
    if nxt is not None and nxt.get("href"):
        from urllib.parse import urljoin
        res.next_url = urljoin(url, nxt["href"])
    return res
