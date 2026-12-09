"""Measures the matching rules against the truth the demo shops keep but never publish.

    python scripts/check_matching.py

Each demo listing records which catalog product it really is (true_model). The matcher
never sees that field; this script compares its answers with it, shop by shop."""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pricewatch.matching import CatalogItem, Matcher  # noqa: E402
from shops.state import load  # noqa: E402


def main() -> None:
    with open(ROOT / "data" / "our_catalog.csv") as f:
        cat = [CatalogItem(r["our_sku"], r["model"], r["brand"], r["product"], r["finish"], float(r["size"]), r["unit"])
               for r in csv.DictReader(f)]
    model_of = {c.sku: c.model for c in cat}
    ours = set(model_of.values())
    m = Matcher(cat)
    st = load()
    print(f"Shop state round {st['tick']}, {len(cat)} products in our catalog\n")
    print(f"{'shop':<11} {'listings':>8} {'should match':>12} {'matched':>8} {'wrong':>6} {'missed':>7}   rules used")
    total = Counter()
    for shop, s in st["shops"].items():
        rows = [l for l in s["listings"] if l["active"]]
        c, rules = Counter(), Counter()
        for l in rows:
            res = m.match(shop, l["sku"], l["name"], l["model"])
            truth = l["true_model"] if l["true_model"] in ours else None
            c["listings"] += 1
            c["should"] += truth is not None
            if res.sku:
                c["matched"] += 1
                rules[res.rule] += 1
                c["wrong"] += model_of[res.sku] != truth
            elif truth:
                c["missed"] += 1
        total.update(c)
        print(f"{shop:<11} {c['listings']:>8} {c['should']:>12} {c['matched']:>8} {c['wrong']:>6} {c['missed']:>7}   "
              + ", ".join(f"{k} {v}" for k, v in rules.most_common()))
    print(f"{'all':<11} {total['listings']:>8} {total['should']:>12} {total['matched']:>8} {total['wrong']:>6} {total['missed']:>7}")
    print("\n'should match' counts listings of products we sell. 'missed' ones end up in the review list,"
          "\nalong with the listings of products we don't sell.")


if __name__ == "__main__":
    main()
