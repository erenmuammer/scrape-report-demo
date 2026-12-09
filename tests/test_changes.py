from pricewatch.changes import Cur, Prev, detect


def kinds(changes):
    return sorted((c.key, c.kind) for c in changes)


def test_price_and_stock_moves():
    prev = {"a": Prev(1000, True), "b": Prev(2000, True), "c": Prev(500, False), "d": Prev(700, True)}
    cur = {"a": Cur(1100, True), "b": Cur(1800, False), "c": Cur(500, True), "d": Cur(700, True)}
    out = detect(prev, cur, complete=True, baseline=False)
    assert kinds(out) == [("a", "price_up"), ("b", "price_down"), ("b", "sold_out"), ("c", "back_in_stock")]
    b = next(c for c in out if c.kind == "price_down")
    assert (b.before, b.after) == ("20.00", "18.00")


def test_new_and_removed():
    prev = {"a": Prev(1000, True), "gone": Prev(900, True), "old": Prev(100, True, active=False)}
    cur = {"a": Cur(1000, True), "fresh": Cur(1500, True), "old": Cur(100, True)}
    assert kinds(detect(prev, cur, complete=True, baseline=False)) == [
        ("fresh", "new"), ("gone", "removed"), ("old", "new")]


def test_incomplete_crawl_never_reports_removals():
    prev = {"a": Prev(1000, True), "b": Prev(900, True)}
    cur = {"a": Cur(1000, True)}
    assert detect(prev, cur, complete=False, baseline=False) == []


def test_missing_price_is_not_a_change():
    # a broken price selector gives None; that must not read as a price change
    prev = {"a": Prev(1000, True)}
    assert detect(prev, {"a": Cur(None, None)}, complete=False, baseline=False) == []


def test_first_run_is_a_baseline():
    cur = {k: Cur(100, True) for k in "abc"}
    assert detect({}, cur, complete=True, baseline=True) == []
