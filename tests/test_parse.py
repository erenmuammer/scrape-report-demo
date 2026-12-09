from pricewatch.parse import parse_listing_page, parse_price, parse_stock, find_model

KW_SEL = {"card": "article.product", "key_attr": "data-sku", "name": ".product-title", "price": ".price",
          "stock": ".stock", "next": "a[rel=next]"}

CLASSIC = """
<article class="product" data-sku="KW1"><h2 class="product-title"><a>Halvard Stainless Frying Pan 28 cm (HA-1728)</a></h2>
<p class="price">$32.99<span class="was">$35.99</span></p><p class="stock">Only 2 left</p></article>
<article class="product" data-sku="KW2"><h2 class="product-title"><a>Corvo Glass Kettle 1.7 L</a></h2>
<p class="price">$1,049.00</p><p class="stock out">Out of stock</p></article>
<nav class="pages"><a rel="next" href="page-2.html">Next</a></nav>
"""

REDESIGN = """
<article class="product" data-sku="KW1"><h2 class="product-title"><a>Halvard Stainless Frying Pan 28 cm</a></h2>
<div class="price-box"><span class="cur">$</span><span class="amount">32.99</span></div><span class="avail">4 available</span></article>
"""


def test_price_formats():
    assert parse_price("$32.99") == 3299
    assert parse_price("$1,049.00") == 104900
    assert parse_price("£51.77") == 5177
    assert parse_price("Price: 7") == 700
    assert parse_price("") is None
    assert parse_price("call us") is None


def test_stock_phrases():
    assert parse_stock("In stock") == (True, None)
    assert parse_stock("Only 3 left") == (True, 3)
    assert parse_stock("Out of stock") == (False, 0)
    assert parse_stock("12 in stock") == (True, 12)
    assert parse_stock("Sold out") == (False, 0)
    assert parse_stock("In Stock (12)") == (True, 12)
    assert parse_stock("7 available") == (True, 7)
    assert parse_stock("Ships soon") == (None, None)


def test_model_codes():
    assert find_model("Halvard Pan (HA-1728)") == "HA-1728"
    assert find_model("Item no. HA1728") == "HA-1728"
    assert find_model("Halvard 11\" Skillet") is None


def test_classic_page():
    res = parse_listing_page(CLASSIC, "https://shop/kettlewick/index.html", KW_SEL)
    assert not res.issues
    assert [i.key for i in res.items] == ["KW1", "KW2"]
    a, b = res.items
    assert (a.price_cents, a.in_stock, a.stock_qty, a.model) == (3299, True, 2, "HA-1728")
    assert (b.price_cents, b.in_stock) == (104900, False)
    assert res.next_url == "https://shop/kettlewick/page-2.html"


def test_layout_change_is_reported_not_skipped():
    res = parse_listing_page(REDESIGN, "https://shop/kettlewick/index.html", KW_SEL)
    # the listing is still recorded, with no price, and both broken selectors are named
    assert len(res.items) == 1 and res.items[0].price_cents is None
    details = [i.detail for i in res.issues]
    assert "price selector '.price' matched nothing in 1 of 1 cards" in details
    assert "stock selector '.stock' matched nothing in 1 of 1 cards" in details


def test_page_without_cards_is_an_issue():
    res = parse_listing_page("<html><body>Maintenance</body></html>", "u", KW_SEL)
    assert res.items == []
    assert res.issues[0].kind == "selector"
    assert "article.product" in res.issues[0].detail


def test_updated_selectors_read_the_redesign():
    sel = dict(KW_SEL, price=".price-box .amount", stock=".avail")
    res = parse_listing_page(REDESIGN, "u", sel)
    assert not res.issues
    assert (res.items[0].price_cents, res.items[0].stock_qty) == (3299, 4)
