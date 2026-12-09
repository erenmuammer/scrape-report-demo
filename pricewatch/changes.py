"""Change detection between the last known state of a shop and what this run saw.

Kept free of I/O so the rules are easy to test and to explain:

- price_up / price_down: both prices known and different. A missing price (for
  example because a selector broke) never counts as a change.
- sold_out / back_in_stock: stock flag known on both sides and flipped.
- new: a listing this shop never showed before. The first run of a shop only
  records a baseline, so it doesn't report hundreds of "new" items.
- removed: a listing that was active and is gone, but only when every page of the
  shop was read. If a page failed, missing items are not reported as removed.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Prev:
    price_cents: int | None
    in_stock: bool | None
    active: bool = True


@dataclass
class Cur:
    price_cents: int | None
    in_stock: bool | None


@dataclass
class Change:
    key: str
    kind: str
    before: str | None
    after: str | None


def fmt_price(c: int | None) -> str | None:
    return None if c is None else f"{c / 100:.2f}"


def detect(prev: dict[str, Prev], cur: dict[str, Cur], *, complete: bool, baseline: bool) -> list[Change]:
    out: list[Change] = []
    for key, c in cur.items():
        p = prev.get(key)
        if p is None or not p.active:
            if not baseline:
                out.append(Change(key, "new", None, fmt_price(c.price_cents)))
            continue
        if p.price_cents is not None and c.price_cents is not None and p.price_cents != c.price_cents:
            kind = "price_up" if c.price_cents > p.price_cents else "price_down"
            out.append(Change(key, kind, fmt_price(p.price_cents), fmt_price(c.price_cents)))
        if p.in_stock is True and c.in_stock is False:
            out.append(Change(key, "sold_out", "in stock", "out of stock"))
        elif p.in_stock is False and c.in_stock is True:
            out.append(Change(key, "back_in_stock", "out of stock", "in stock"))
    if complete and not baseline:
        for key, p in prev.items():
            if p.active and key not in cur:
                out.append(Change(key, "removed", fmt_price(p.price_cents), None))
    return out
