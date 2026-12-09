import csv
import random

import pytest

from pricewatch.matching import CatalogItem, Matcher, sizes_in
from shops import state as shop_state

CAT = [
    CatalogItem("FH-1", "HA-1728", "Halvard", "Frying Pan", "Stainless", 28, "cm"),
    CatalogItem("FH-2", "HA-2136", "Halvard", "Frying Pan", "Stainless", 32, "cm"),
    CatalogItem("FH-3", "TR-4410", "Tamsin & Rowe", "Dutch Oven", "Enamel", 5.2, "l"),
    CatalogItem("FH-4", "CO-1111", "Corvo", "Mixing Bowl Set", "Glass", 3, "pc"),
    CatalogItem("FH-5", "CO-2222", "Corvo", "Mixing Bowl Set", "Glass", 5, "pc"),
]


@pytest.fixture
def m():
    return Matcher(CAT)


def test_model_code_wins(m):
    r = m.match("x", "1", "Some odd name HA1728")
    assert (r.sku, r.rule) == ("FH-1", "model")


def test_brand_type_size_with_unit_conversion(m):
    assert m.match("copperlane", "1", 'Halvard 11" Stainless Skillet').sku == "FH-1"     # 28 cm is 11 in
    assert m.match("copperlane", "2", 'Halvard 13" Stainless Skillet').sku == "FH-2"     # 32 cm is 13 in
    assert m.match("copperlane", "3", "T&R 5.5 qt Enamel Dutch Oven").sku == "FH-3"      # 5.2 L is 5.5 qt
    assert m.match("panfield", "4", "TAMSIN AND ROWE - dutch oven, 5.2l, enamel").sku == "FH-3"
    assert m.match("panfield", "5", "CORVO - mixing bowl set, 5 pc, glass").sku == "FH-5"


def test_wrong_finish_is_not_matched(m):
    r = m.match("x", "1", "Halvard Nonstick Frying Pan 28 cm")
    assert r.sku is None


def test_vague_names_go_to_review(m):
    r = m.match("x", "1", "Halvard Pan (large)")
    assert r.sku is None and "no size" in r.note
    assert m.match("x", "2", "Norrin Copper Butter Warmer 0.3 L").note == "brand not in our catalog"


def test_override_wins():
    m = Matcher(CAT, {("kettlewick", "KW1"): "FH-2", ("kettlewick", "KW2"): None})
    assert m.match("kettlewick", "KW1", "anything").sku == "FH-2"
    assert m.match("kettlewick", "KW2", "Halvard Stainless Frying Pan 28 cm (HA-1728)").sku is None


def test_sizes_in():
    assert sizes_in('Halvard 9" Skillet') == [(9.0, "in")]
    assert sizes_in("VANTOR - kettle, 1.7l, glass") == [(1.7, "l")]
    assert sizes_in("Corvo Mixing Bowl Set 3-piece") == [(3.0, "pc")]


def test_against_ground_truth(tmp_path, monkeypatch):
    """Runs the matcher over every listing of the three demo shops and compares with the
    true model codes the shops know but never show. No match may be wrong."""
    monkeypatch.setattr(shop_state, "OUR_CATALOG", tmp_path / "our.csv")
    st = shop_state.init_state()
    for _ in range(5):
        st = shop_state.tick(st)
    with open(tmp_path / "our.csv") as f:
        rows = list(csv.DictReader(f))
    cat = [CatalogItem(r["our_sku"], r["model"], r["brand"], r["product"], r["finish"], float(r["size"]), r["unit"])
           for r in rows]
    sku_model = {c.sku: c.model for c in cat}
    ours = {c.model for c in cat}
    m = Matcher(cat)
    wrong, found, possible = [], 0, 0
    for shop, s in st["shops"].items():
        for l in s["listings"]:
            res = m.match(shop, l["sku"], l["name"], l["model"])
            truth = l["true_model"] if l["true_model"] in ours else None
            possible += truth is not None
            if res.sku:
                found += 1
                if sku_model[res.sku] != truth:
                    wrong.append((shop, l["name"], res.sku, truth))
    assert wrong == []
    assert found / possible > 0.95
