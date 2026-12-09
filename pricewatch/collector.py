"""One run: read every source, store what was seen, work out what changed, match new listings."""
from __future__ import annotations

import csv
import re
import logging
import sqlite3
from pathlib import Path

from pricewatch import changes as ch
from pricewatch.db import now_iso
from pricewatch.fetch import PoliteClient
from pricewatch.matching import CatalogItem, Matcher
from pricewatch.parse import Issue
from pricewatch.sources import SourceResult, collect

log = logging.getLogger("pricewatch.collector")


def load_overrides(path: Path) -> dict:
    out = {}
    if path.exists():
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                out[(r["source"], r["key"])] = r["our_sku"] or None
    return out


def make_matcher(con: sqlite3.Connection, overrides_path: Path) -> Matcher:
    cat = [CatalogItem(r["sku"], r["model"], r["brand"], r["product"], r["finish"], r["size"], r["unit"])
           for r in con.execute("SELECT * FROM products")]
    return Matcher(cat, load_overrides(overrides_path))


def previous_state(con, source: str) -> dict[str, ch.Prev]:
    """Last known price and stock of every listing of this source."""
    rows = con.execute("""
        SELECT l.key, l.active, o.price_cents, o.in_stock
        FROM listings l
        LEFT JOIN observations o ON o.listing_id = l.id AND o.run_id = (
            SELECT MAX(o2.run_id) FROM observations o2 WHERE o2.listing_id = l.id AND o2.price_cents IS NOT NULL)
        WHERE l.source = ?""", (source,))
    return {r["key"]: ch.Prev(r["price_cents"], None if r["in_stock"] is None else bool(r["in_stock"]), bool(r["active"]))
            for r in rows}


def previous_stock(con, source: str) -> dict[str, bool | None]:
    rows = con.execute("""
        SELECT l.key, o.in_stock FROM listings l
        JOIN observations o ON o.listing_id = l.id AND o.run_id = (
            SELECT MAX(o2.run_id) FROM observations o2 WHERE o2.listing_id = l.id AND o2.in_stock IS NOT NULL)
        WHERE l.source = ?""", (source,))
    return {r["key"]: None if r["in_stock"] is None else bool(r["in_stock"]) for r in rows}


def store(con, run_id: int, src: dict, res: SourceResult, matcher: Matcher) -> dict:
    source = src["id"]
    baseline = con.execute("SELECT COUNT(*) FROM listings WHERE source = ?", (source,)).fetchone()[0] == 0
    prev = previous_state(con, source)
    # price and stock may come from different runs when a selector was broken in between
    for k, stock in previous_stock(con, source).items():
        if k in prev:
            prev[k].in_stock = stock
    cur = {it.key: ch.Cur(it.price_cents, it.in_stock) for it in res.items}
    found = ch.detect(prev, cur, complete=res.complete, baseline=baseline)

    ids = {}
    for it in res.items:
        row = con.execute("SELECT id, product_sku, name, match_rule FROM listings WHERE source=? AND key=?",
                          (source, it.key)).fetchone()
        if row is None:
            m = matcher.match(source, it.key, it.name, it.model) if src["match"] else None
            cur_ = con.execute(
                """INSERT INTO listings(source, key, name, model, url, currency, first_run, last_run, active,
                   product_sku, match_rule, match_score) VALUES (?,?,?,?,?,?,?,?,1,?,?,?)""",
                (source, it.key, it.name, it.model, it.url, src["currency"], run_id, run_id,
                 m.sku if m else None, (m.rule + (": " + m.note if m.note else "")) if m else "not matched (source off)",
                 m.score if m else None))
            ids[it.key] = cur_.lastrowid
        else:
            ids[it.key] = row["id"]
            con.execute("UPDATE listings SET last_run=?, active=1, name=?, url=? WHERE id=?",
                        (run_id, it.name, it.url, row["id"]))
        con.execute("INSERT OR REPLACE INTO observations VALUES (?,?,?,?,?)",
                    (run_id, ids[it.key], it.price_cents,
                     None if it.in_stock is None else int(it.in_stock), it.stock_qty))
    for c in found:
        lid = ids.get(c.key)
        if lid is None:   # removed: look the listing up
            lid = con.execute("SELECT id FROM listings WHERE source=? AND key=?", (source, c.key)).fetchone()[0]
            con.execute("UPDATE listings SET active=0 WHERE id=?", (lid,))
        con.execute("INSERT INTO changes(run_id, listing_id, kind, before_value, after_value) VALUES (?,?,?,?,?)",
                    (run_id, lid, c.kind, c.before, c.after))
    con.execute("""INSERT INTO checks(run_id, source, method, status, pages_ok, pages_failed, items, requests, retries, duration_s)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (run_id, source, res.method, res.status, res.pages_ok, res.pages_failed, len(res.items),
                 res.requests, res.retries, res.duration_s))
    # identical issues on many pages are folded into one line with a page count
    folded: dict[tuple, list] = {}
    for i in res.issues:
        folded.setdefault((i.kind, i.detail if i.kind != "selector" else i.detail.split(" in ")[0]), []).append(i)
    for (kind, detail), group in folded.items():
        text = group[0].detail
        if len(group) > 1:
            nums = [re.search(r"in (\d+) of (\d+) cards", g.detail) for g in group]
            if all(nums):
                text = (f"{detail} in {sum(int(n.group(1)) for n in nums)} of {sum(int(n.group(2)) for n in nums)} "
                        f"cards, across {len(group)} pages")
            else:
                text = f"{detail} on {len(group)} pages"
        con.execute("INSERT INTO issues(run_id, source, kind, detail, url) VALUES (?,?,?,?,?)",
                    (run_id, source, kind, text, group[0].url))
    if not res.complete and res.status != "failed":
        con.execute("INSERT INTO issues(run_id, source, kind, detail, url) VALUES (?,?,?,?,?)",
                    (run_id, source, "note", "some pages or fields could not be read, so this shop's missing items were not reported as removed and unreadable prices kept their last known value", None))
    counts = {}
    for c in found:
        counts[c.kind] = counts.get(c.kind, 0) + 1
    return {"source": source, "status": res.status, "items": len(res.items), "baseline": baseline, **counts}


def run(con: sqlite3.Connection, sources: list[dict], trigger: str, overrides_path: Path,
        client: PoliteClient | None = None) -> int:
    client = client or PoliteClient()
    run_id = con.execute("INSERT INTO runs(started_at, trigger) VALUES (?,?)", (now_iso(), trigger)).lastrowid
    con.commit()
    matcher = make_matcher(con, overrides_path)
    statuses, rounds = [], []
    try:
        for src in sources:
            try:
                res = collect(src, client)
            except Exception as e:   # a crash in one source must not stop the others
                log.exception("source %s crashed", src["id"])
                res = SourceResult(src["id"], src["method"], pages_failed=1)
                res.issues.append(Issue("crash", f"{type(e).__name__}: {str(e).splitlines()[0][:200]}", src["start_url"]))
            summary = store(con, run_id, src, res, matcher)
            con.commit()
            statuses.append(res.status)
            if res.shop_round is not None:
                rounds.append(res.shop_round)
            log.info("stored %s", summary)
            print("  " + "  ".join(f"{k}={v}" for k, v in summary.items()))
    finally:
        client.close()
        status = "ok" if all(s == "ok" for s in statuses) else ("failed" if all(s == "failed" for s in statuses) else "partial")
        con.execute("UPDATE runs SET finished_at=?, status=?, shop_round=? WHERE id=?",
                    (now_iso(), status, max(rounds) if rounds else None, run_id))
        con.commit()
    return run_id
