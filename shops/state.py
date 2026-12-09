"""State of the three demo shops, and the script that changes it between runs.

    python -m shops.state init            start over from the base catalog
    python -m shops.state tick            apply one round of changes (prices, stock, listings)
    python -m shops.state show            print a short summary

Each shop lists most of the made-up catalog under its own naming style, plus a
few items nobody else sells. A tick moves some prices, sells some items out,
restocks others, adds and removes listings. It also flips Kettlewick between
its normal page layout and a redesigned one now and then, so the collector has
to deal with a selector that stops matching.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

from shops.catalog import build_catalog, Product

ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = ROOT / "state" / "shops.json"
OUR_CATALOG = ROOT / "data" / "our_catalog.csv"

SHOPS = ["kettlewick", "panfield", "copperlane"]

# Items only one shop sells. They never match our catalog and end up in the review list.
EXCLUSIVES = {
    "kettlewick": ["Norrin Copper Butter Warmer 0.3 L", "Aldous Pasta Drying Rack", "Norrin Copper Saute Pan 24 cm",
                   "Wexley Salad Spinner 5 L", "Aldous Herb Scissors", "Kettlewick Gift Card 50"],
    "panfield": ["ALDOUS - mandoline slicer, adjustable", "WEXLEY - pizza stone, 33cm", "NORRIN - milk frother, 0.25l",
                 "PANFIELD - kitchen towel set, 4 pc", "WEXLEY - bread box, bamboo"],
    "copperlane": ["Wexley 12\" Pizza Peel", "Aldous Spice Rack 20-Jar", "Norrin 2 qt Butter Pot",
                   "Copperlane Seasoning Oil 8 oz", "Wexley Oven Mitt Pair"],
}

# Items written so loosely that the rules can't place them with confidence.
VAGUE = {
    "kettlewick": ["Halvard Pan (large)", "Corvo Knife Set"],
    "panfield": ["BRENNICK - pot", "ELLERY - kettle, colour edition"],
    "copperlane": ["Kilnworth Skillet", "Vantor Cookware Bundle"],
}


def inches(cm: float) -> int:
    return round(cm / 2.54)


def quarts(l: float) -> float:
    return round(l * 1.05669 * 2) / 2


def typo(word: str, rng: random.Random) -> str:
    """Drops or swaps one letter, the way rushed product data entry does."""
    i = rng.randrange(1, len(word) - 1)
    return word[:i] + word[i + 1:] if rng.random() < 0.5 else word[:i - 1] + word[i] + word[i - 1] + word[i + 1:]


def shop_name(shop: str, p: Product, rng: random.Random) -> tuple[str, bool]:
    """Name a product the way this shop would, and say whether the model code is shown.
    About 6% of names get a typo in the product type, and about 3% leave the size out."""
    name, show = _shop_name(shop, p, rng)
    if not show:
        r = rng.random()
        if r < 0.06:
            words = [w for w in p.ptype.split() if len(w) > 4]
            if words:
                w = rng.choice(words)
                for variant in (w, w.lower()):
                    if variant in name:
                        name = name.replace(variant, typo(variant, rng), 1)
                        break
        elif r < 0.09:
            for size in (p.size_label(), f"{p.size:g}cm", f"{p.size:g}l", f'{inches(p.size)}"'):
                if size in name:
                    name = name.replace(size, "").replace(" ,", ",").replace("  ", " ").strip(", ")
                    break
    return name, show


def _shop_name(shop: str, p: Product, rng: random.Random) -> tuple[str, bool]:
    if shop == "kettlewick":
        show = rng.random() < 0.75
        name = f"{p.brand} {p.finish} {p.ptype} {p.size_label()}"
        if show:
            name += f" ({p.model})"
        return name, show
    if shop == "panfield":
        size = {"cm": f"{p.size:g}cm", "l": f"{p.size:g}l", "pc": f"{p.size:g} pc"}[p.unit]
        brand = p.brand.upper().replace("&", "AND")
        return f"{brand} - {p.ptype.lower()}, {size}, {p.finish.lower()}", rng.random() < 0.8
    # copperlane, US style
    brand = p.brand.replace("Tamsin & Rowe", "T&R")
    if p.unit == "cm":
        size = f'{inches(p.size)}"'
    elif p.unit == "l":
        size = f"{quarts(p.size):g} qt" if p.size >= 2 else f"{p.size:g} L"
    else:
        size = f"{p.size:g}-Pc"
    ptype = {"Frying Pan": "Skillet", "Baking Sheet": "Sheet Pan", "Chef's Knife": "Chef Knife"}.get(p.ptype, p.ptype)
    show = rng.random() < 0.55
    name = f"{brand} {size} {p.finish} {ptype}"
    if show:
        name += f" {p.model.replace('-', '')}"
    return name, show


def price_for(shop: str, p: Product, rng: random.Random) -> float:
    factor = {"kettlewick": 1.0, "panfield": 0.97, "copperlane": 1.04}[shop] * rng.uniform(0.9, 1.12)
    return round(int(p.base_price * factor) + rng.choice([0.99, 0.49, 0.95]), 2)


def init_state(seed: int = 11) -> dict:
    rng = random.Random(seed)
    catalog = build_catalog()
    shops = {}
    for shop in SHOPS:
        listings = []
        carry = 0.86 if shop != "copperlane" else 0.78
        for i, p in enumerate(catalog):
            if rng.random() > carry:
                continue
            name, show_model = shop_name(shop, p, rng)
            listings.append(new_listing(shop, len(listings), name, p.model if show_model else None, p.model,
                                        p.category, price_for(shop, p, rng), rng))
        for name in EXCLUSIVES[shop] + VAGUE[shop]:
            listings.append(new_listing(shop, len(listings), name, None, None, "Other",
                                        round(rng.uniform(9, 80)) + 0.99, rng))
        shops[shop] = {"listings": listings, "layout": "classic"}
    state = {"tick": 0, "seed": seed, "shops": shops, "log": []}
    write_our_catalog(catalog, rng)
    return state


def new_listing(shop, idx, name, shown_model, true_model, category, price, rng):
    prefix = {"kettlewick": "KW", "panfield": "PF", "copperlane": "CL"}[shop]
    stock = rng.choice([0] + [rng.randint(1, 40)] * 9)
    return {
        "sku": f"{prefix}{10000 + idx * 7}",
        "name": name,
        "model": shown_model,          # what the shop shows, may be None
        "true_model": true_model,      # ground truth, used only by tests, never rendered
        "category": category,
        "price": price,
        "was_price": None,
        "stock": stock,
        "active": True,
    }


def write_our_catalog(catalog: list[Product], rng: random.Random) -> None:
    """Fernhill Kitchen Supply, the made-up retailer who wants to watch its competitors."""
    OUR_CATALOG.parent.mkdir(parents=True, exist_ok=True)
    rows = ["our_sku,model,brand,product,finish,size,unit,category,our_price"]
    for i, p in enumerate(catalog):
        if rng.random() < 0.04:
            continue
        price = round(int(p.base_price * rng.uniform(0.9, 1.0)) + 0.99, 2)
        product = p.ptype.replace(",", "")
        rows.append(f"FH-{1000 + i},{p.model},{p.brand},{product},{p.finish},{p.size:g},{p.unit},{p.category},{price}")
    OUR_CATALOG.write_text("\n".join(rows) + "\n")


def tick(state: dict) -> dict:
    """One round of changes. Seeded by the tick number, so a rerun gives the same result."""
    state["tick"] += 1
    t = state["tick"]
    rng = random.Random(state["seed"] * 1000 + t)
    catalog = {p.model: p for p in build_catalog()}
    summary = {"tick": t}
    for shop in SHOPS:
        s = state["shops"][shop]
        active = [l for l in s["listings"] if l["active"]]
        ups = downs = sold_out = restocked = added = removed = 0
        # a sale on one category now and then
        sale_cat = rng.choice(["Pans", "Pots", "Baking"] + [None] * 30)
        for l in active:
            r = rng.random()
            if sale_cat and l["category"] == sale_cat and rng.random() < 0.25:
                l["was_price"] = l["was_price"] or l["price"]
                l["price"] = round(l["price"] * rng.uniform(0.75, 0.9), 2)
                downs += 1
            elif r < 0.007:
                l["was_price"] = None
                l["price"] = round(l["price"] * rng.uniform(1.03, 1.15), 2)
                ups += 1
            elif r < 0.016:
                l["price"] = round(l["price"] * rng.uniform(0.85, 0.97), 2)
                downs += 1
            elif l["was_price"] and r < 0.06:
                l["price"], l["was_price"] = l["was_price"], None    # sale ends
                ups += 1
            # stock moves
            if l["stock"] > 0:
                if rng.random() < 0.008:
                    l["stock"] = 0
                    sold_out += 1
                else:
                    l["stock"] = max(1, l["stock"] - rng.randint(0, 3))
            elif rng.random() < 0.12:
                l["stock"] = rng.randint(3, 30)
                restocked += 1
        # listings come and go
        for _ in range(1 if rng.random() < 0.3 else 0):
            if len(active) > 50:
                victim = rng.choice(active)
                victim["active"] = False
                active.remove(victim)
                removed += 1
        carried = {l["true_model"] for l in s["listings"] if l["true_model"]}
        missing = [m for m in catalog if m not in carried]
        for m in rng.sample(missing, k=min(len(missing), 1 if rng.random() < 0.4 else 0)):
            p = catalog[m]
            name, show = shop_name(shop, p, rng)
            s["listings"].append(new_listing(shop, len(s["listings"]), name, p.model if show else None, p.model,
                                             p.category, price_for(shop, p, rng), rng))
            s["listings"][-1]["stock"] = rng.randint(5, 30)
            added += 1
        # Kettlewick tries a redesigned product card every fifth round, then rolls it back
        if shop == "kettlewick":
            s["layout"] = "redesign" if t % 5 == 3 else "classic"
        summary[shop] = dict(up=ups, down=downs, sold_out=sold_out, restocked=restocked,
                             added=added, removed=removed, layout=s.get("layout"))
    state["log"].append(summary)
    state["log"] = state["log"][-50:]
    return state


def load() -> dict:
    return json.loads(STATE_FILE.read_text())


def save(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1))


def main(argv: list[str]) -> None:
    cmd = argv[0] if argv else "show"
    if cmd == "init":
        save(init_state())
        print("shops reset to tick 0")
    elif cmd == "tick":
        n = int(argv[1]) if len(argv) > 1 else 1
        st = load()
        for _ in range(n):
            st = tick(st)
            print(json.dumps(st["log"][-1]))
        save(st)
    else:
        st = load()
        print("tick", st["tick"])
        for shop in SHOPS:
            ls = st["shops"][shop]["listings"]
            act = [l for l in ls if l["active"]]
            print(f"  {shop:11} {len(act)} listed, {sum(1 for l in act if l['stock'] == 0)} out of stock, layout {st['shops'][shop]['layout']}")


if __name__ == "__main__":
    main(sys.argv[1:])
