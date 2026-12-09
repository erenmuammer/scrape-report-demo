import httpx

from pricewatch import db
from pricewatch.collector import store
from pricewatch.fetch import FetchError, PoliteClient
from pricewatch.matching import CatalogItem, Matcher
from pricewatch.parse import Issue, Item
from pricewatch.sources import SourceResult


def client_with(handler):
    sleeps = []
    c = PoliteClient(min_interval=0, sleep=sleeps.append)
    c.client = httpx.Client(transport=httpx.MockTransport(handler))
    return c, sleeps


def test_retries_then_succeeds_and_honours_retry_after():
    calls = {"n": 0}

    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(404)
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        if calls["n"] == 2:
            return httpx.Response(503)
        return httpx.Response(200, text="ok")

    c, sleeps = client_with(handler)
    assert c.get("https://shop.test/catalog").text == "ok"
    assert c.stats.retries == 2
    assert sleeps[0] == 3.0            # Retry-After respected
    assert sleeps[1] == 3.0            # backoff 1.5 * 2


def test_gives_up_after_max_attempts():
    c, _ = client_with(lambda req: httpx.Response(404 if req.url.path == "/robots.txt" else 500))
    try:
        c.get("https://shop.test/catalog")
        raise AssertionError("should have failed")
    except FetchError as e:
        assert "HTTP 500 after 4 attempts" in str(e)


def test_robots_disallow_is_respected():
    def handler(req):
        if req.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, text="ok")
    c, _ = client_with(handler)
    try:
        c.get("https://shop.test/private/list")
        raise AssertionError("should have been blocked")
    except FetchError as e:
        assert "robots.txt" in str(e)


def test_store_records_history_and_skips_removals_on_partial_runs(tmp_path):
    con = db.connect(tmp_path / "t.db")
    con.execute("INSERT INTO products VALUES ('FH-1','HA-1728','Halvard','Frying Pan','Stainless',28,'cm','Pans',3499)")
    matcher = Matcher([CatalogItem("FH-1", "HA-1728", "Halvard", "Frying Pan", "Stainless", 28, "cm")])
    src = {"id": "kettlewick", "match": True, "currency": "USD"}

    def run(items, pages_failed=0, issues=()):
        rid = con.execute("INSERT INTO runs(started_at) VALUES ('2026-01-01T00:00:00+00:00')").lastrowid
        res = SourceResult("kettlewick", "http", items=items, pages_ok=1, pages_failed=pages_failed, issues=list(issues))
        store(con, rid, src, res, matcher)
        return rid

    a = Item("KW1", "Halvard Stainless Frying Pan 28 cm (HA-1728)", 3299, True, model="HA-1728")
    b = Item("KW2", "Norrin Butter Warmer", 1999, True)
    run([a, b])                                   # baseline
    assert con.execute("SELECT COUNT(*) FROM changes").fetchone()[0] == 0
    assert con.execute("SELECT product_sku FROM listings WHERE key='KW1'").fetchone()[0] == "FH-1"

    a2 = Item("KW1", a.name, 2999, False, model="HA-1728")
    r2 = run([a2], pages_failed=1, issues=[Issue("http", "HTTP 500 after 4 attempts")])
    kinds = sorted(r[0] for r in con.execute("SELECT kind FROM changes WHERE run_id=?", (r2,)))
    assert kinds == ["price_down", "sold_out"]    # KW2 missing, but the run was partial: not removed

    r3 = run([a2, ])                              # complete run: now KW2 is really gone
    assert [r[0] for r in con.execute("SELECT kind FROM changes WHERE run_id=?", (r3,))] == ["removed"]
    hist = con.execute("SELECT price_cents FROM observations o JOIN listings l ON l.id=o.listing_id "
                       "WHERE l.key='KW1' ORDER BY run_id").fetchall()
    assert [h[0] for h in hist] == [3299, 2999, 2999]
