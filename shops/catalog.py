"""Made-up product catalog shared by the three demo shops.

Everything here is invented: the brands, the products and the model codes.
The catalog is generated from a fixed seed so every machine builds the same one.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, asdict

BRANDS = ["Halvard", "Brennick", "Kilnworth", "Ellery", "Corvo", "Pelling", "Tamsin & Rowe", "Vantor"]

# type, unit, sizes, base price in dollars at the first size, price step per size
TYPES = [
    ("Frying Pan", "cm", [20, 24, 28, 32], 29, 7),
    ("Saucepan", "cm", [16, 18, 20], 34, 6),
    ("Stock Pot", "l", [6, 8, 12], 49, 12),
    ("Dutch Oven", "l", [3.8, 5.2, 6.7], 89, 25),
    ("Wok", "cm", [30, 36], 39, 9),
    ("Chef's Knife", "cm", [15, 20, 23], 45, 12),
    ("Cutting Board", "cm", [30, 40, 50], 22, 8),
    ("Kettle", "l", [1.2, 1.7], 39, 10),
    ("French Press", "l", [0.35, 1.0], 24, 9),
    ("Mixing Bowl Set", "pc", [3, 5], 27, 10),
    ("Baking Sheet", "cm", [33, 45], 16, 5),
    ("Colander", "cm", [24, 28], 18, 4),
    ("Teapot", "l", [0.8, 1.2], 32, 8),
    ("Grill Pan", "cm", [26, 28], 42, 6),
    ("Storage Jar Set", "pc", [3, 6], 21, 9),
]

FINISHES = ["Nonstick", "Stainless", "Cast Iron", "Enamel", "Carbon Steel", "Bamboo", "Glass", "Ceramic"]
FINISH_FOR = {
    "Frying Pan": ["Nonstick", "Stainless", "Cast Iron", "Carbon Steel"],
    "Saucepan": ["Stainless", "Nonstick", "Enamel"],
    "Stock Pot": ["Stainless", "Enamel"],
    "Dutch Oven": ["Cast Iron", "Enamel"],
    "Wok": ["Carbon Steel", "Nonstick"],
    "Chef's Knife": ["Stainless", "Carbon Steel"],
    "Cutting Board": ["Bamboo", "Walnut", "Maple"],
    "Kettle": ["Stainless", "Glass", "Enamel"],
    "French Press": ["Glass", "Stainless"],
    "Mixing Bowl Set": ["Stainless", "Glass", "Ceramic"],
    "Baking Sheet": ["Aluminium", "Nonstick"],
    "Colander": ["Stainless", "Enamel"],
    "Teapot": ["Ceramic", "Cast Iron", "Glass"],
    "Grill Pan": ["Cast Iron", "Nonstick"],
    "Storage Jar Set": ["Glass", "Ceramic"],
}

CATEGORY = {
    "Frying Pan": "Pans", "Saucepan": "Pans", "Stock Pot": "Pots", "Dutch Oven": "Pots",
    "Wok": "Pans", "Grill Pan": "Pans", "Chef's Knife": "Knives & Boards", "Cutting Board": "Knives & Boards",
    "Kettle": "Tea & Coffee", "French Press": "Tea & Coffee", "Teapot": "Tea & Coffee",
    "Mixing Bowl Set": "Baking", "Baking Sheet": "Baking", "Colander": "Prep & Storage",
    "Storage Jar Set": "Prep & Storage",
}


@dataclass
class Product:
    model: str          # e.g. "HV-2840"
    brand: str
    ptype: str
    finish: str
    size: float
    unit: str           # cm, l or pc
    category: str
    base_price: float   # dollars

    def size_label(self) -> str:
        s = f"{self.size:g}"
        return {"cm": f"{s} cm", "l": f"{s} L", "pc": f"{s}-piece"}[self.unit]

    def to_dict(self):
        return asdict(self)


def build_catalog(seed: int = 7) -> list[Product]:
    rng = random.Random(seed)
    products: list[Product] = []
    for brand in BRANDS:
        prefix = "".join(w[0] for w in brand.replace("&", "").split())[:2].upper()
        if len(prefix) < 2:
            prefix = brand[:2].upper()
        for ptype, unit, sizes, base, step in TYPES:
            # each brand makes most product types, not all of them
            if rng.random() < 0.18:
                continue
            finish = rng.choice(FINISH_FOR[ptype])
            for i, size in enumerate(sizes):
                code_num = rng.randint(10, 99) * 100 + i * 10 + rng.randint(0, 9)
                brand_factor = 0.8 + 0.45 * (BRANDS.index(brand) % 4) / 3
                price = (base + step * i) * brand_factor * rng.uniform(0.92, 1.1)
                products.append(Product(
                    model=f"{prefix}-{code_num}", brand=brand, ptype=ptype, finish=finish,
                    size=size, unit=unit, category=CATEGORY[ptype], base_price=int(price) + 0.99,
                ))
    # model codes must be unique
    seen = set()
    for p in products:
        while p.model in seen:
            p.model = p.model[:-1] + str((int(p.model[-1]) + 1) % 10)
        seen.add(p.model)
    return products


if __name__ == "__main__":
    cat = build_catalog()
    print(len(cat), "products")
    for p in cat[:5]:
        print(p)
