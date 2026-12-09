"""Matches competitor listings to our own catalog, with rules a person can check.

Rules, tried in order. The first one that gives exactly one product wins.

1. model code: the listing shows a model code (HA-6000, HA6000) that is in our catalog.
2. brand + type + size: same brand (after aliases), same product type (after synonyms)
   and the same size once units are converted (cm and inches, litres and quarts).
   If the finish is in the name it must agree too.
3. close name: same brand, size doesn't contradict, and the token similarity of the
   names is at least 0.88. These are marked "check" in the review list.

Anything else is unmatched and goes to the review list. Overrides in
data/match_overrides.csv always win (shop,key,our_sku; our_sku empty means "ignore").
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from pricewatch.parse import find_model

BRAND_ALIASES = {
    "t&r": "tamsin & rowe", "tamsin and rowe": "tamsin & rowe", "tamsin & rowe": "tamsin & rowe",
}
TYPE_SYNONYMS = {
    "skillet": "frying pan", "fry pan": "frying pan", "frypan": "frying pan",
    "sheet pan": "baking sheet", "chef knife": "chef's knife", "chefs knife": "chef's knife",
    "cocotte": "dutch oven",
}
FINISHES = ["nonstick", "stainless", "cast iron", "enamel", "carbon steel", "bamboo", "glass", "ceramic",
            "walnut", "maple", "aluminium"]


@dataclass
class CatalogItem:
    sku: str
    model: str
    brand: str
    product: str
    finish: str
    size: float
    unit: str


@dataclass
class Match:
    sku: str | None
    rule: str             # model, brand+type+size, close name, override, none
    score: float
    note: str = ""


def norm(s: str) -> str:
    s = s.lower().replace("’", "'")
    s = re.sub(r"[^a-z0-9&.'\" ]+", " ", s)
    return " ".join(s.split())


def brand_of(name: str, brands: list[str]) -> str | None:
    n = norm(name)
    for alias, real in BRAND_ALIASES.items():
        if n.startswith(alias + " ") or n.startswith(alias.replace("&", "and") + " "):
            return real
    for b in sorted(brands, key=len, reverse=True):
        nb = norm(b)
        if n.startswith(nb + " ") or n == nb or n.startswith(nb.replace("&", "and") + " "):
            return nb
    return None


def type_of(name: str, types: list[str]) -> str | None:
    n = norm(name)
    for syn, real in TYPE_SYNONYMS.items():
        if re.search(rf"\b{re.escape(syn)}\b", n):
            return real
    for t in sorted(types, key=len, reverse=True):
        if re.search(rf"\b{re.escape(norm(t))}\b", n):
            return norm(t)
    return None


def finish_of(name: str) -> str | None:
    n = norm(name)
    for f in FINISHES:
        if re.search(rf"\b{f}\b", n):
            return f
    return None


SIZE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(cm|l|qt|in|pc|-piece|-pc)\b|(\d+(?:\.\d+)?)"')


def sizes_in(name: str) -> list[tuple[float, str]]:
    """All sizes in a name, as (value, unit) with unit cm, in, l, qt or pc."""
    n = name.lower().replace("\u201d", '"')
    found = []
    for m in SIZE_RE.finditer(n):
        if m.group(1):
            value, unit = m.group(1), {"-piece": "pc", "-pc": "pc"}.get(m.group(2), m.group(2))
        else:
            value, unit = m.group(3), "in"
        found.append((float(value), unit))
    return found


def size_fits(item: CatalogItem, value: float, unit: str) -> bool:
    if unit == item.unit:
        return abs(value - item.size) < 0.01
    if item.unit == "cm" and unit == "in":
        return round(item.size / 2.54) == round(value)
    if item.unit == "l" and unit == "qt":
        return abs(round(item.size * 1.05669 * 2) / 2 - value) < 0.01
    return False


def size_status(item: CatalogItem, sizes: list[tuple[float, str]]) -> str:
    if not sizes:
        return "unknown"
    return "fits" if any(size_fits(item, v, u) for v, u in sizes) else "conflicts"


class Matcher:
    def __init__(self, catalog: list[CatalogItem], overrides: dict[tuple[str, str], str | None] | None = None):
        self.catalog = catalog
        self.by_model = {c.model: c for c in catalog}
        self.brands = sorted({c.brand for c in catalog})
        self.types = sorted({c.product for c in catalog})
        self.overrides = overrides or {}

    def match(self, source: str, key: str, name: str, model: str | None = None) -> Match:
        if (source, key) in self.overrides:
            sku = self.overrides[(source, key)]
            return Match(sku, "override", 1.0, "set by hand in match_overrides.csv")
        code = model or find_model(name)
        if code and code in self.by_model:
            return Match(self.by_model[code].sku, "model", 1.0, f"model code {code}")
        brand = brand_of(name, self.brands)
        if brand is None:
            return Match(None, "none", 0.0, "brand not in our catalog")
        ptype = type_of(name, self.types)
        finish = finish_of(name)
        sizes = sizes_in(name)
        same_brand = [c for c in self.catalog if norm(c.brand) == brand]
        if ptype and sizes:
            cands = [c for c in same_brand if norm(c.product) == ptype and size_status(c, sizes) == "fits"
                     and (finish is None or norm(c.finish) == finish)]
            if len(cands) == 1:
                return Match(cands[0].sku, "brand+type+size", 0.95, f"{brand}, {ptype}, size {sizes[0][0]:g} {sizes[0][1]}")
            if len(cands) > 1:
                return Match(None, "none", 0.0, f"{len(cands)} products fit brand, type and size")
        # close name: compare against our own wording of each product
        best, best_score = None, 0.0
        for c in same_brand:
            if size_status(c, sizes) == "conflicts":
                continue
            ours = f"{c.brand} {c.finish} {c.product} {c.size:g} {c.unit}"
            score = fuzz.token_set_ratio(norm(name), norm(ours)) / 100
            if score > best_score:
                best, best_score = c, score
        if best is not None and best_score >= 0.88 and sizes:
            return Match(best.sku, "close name", round(best_score, 2), f"name similarity {best_score:.2f}, check")
        hint = f"closest: {best.sku} at {best_score:.2f}" if best else "no product of that brand fits"
        if not sizes:
            hint = "no size in the name; " + hint
        return Match(None, "none", round(best_score, 2), hint)
