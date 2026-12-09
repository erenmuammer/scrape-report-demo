"""The daily report: what went up, what went down, what sold out, new and removed listings,
and which checks failed. Every number and every sentence comes from the database.
No language model is involved; the summary is a few sentences filled in from counts."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from pricewatch.db import now_iso

TEMPLATES = Path(__file__).parent / "templates"
SHOP_NAMES = {"kettlewick": "Kettlewick", "panfield": "Panfield", "copperlane": "Copperlane", "books": "Books to Scrape"}
KINDS = ["price_up", "price_down", "sold_out", "back_in_stock", "new", "removed"]


def unit_label(size: float, unit: str) -> str:
    return {"cm": f"{size:g} cm", "l": f"{size:g} L", "pc": f"{size:g}-piece"}.get(unit, f"{size:g} {unit}")


def product_label(r) -> str:
    return f"{r['brand']} {r['finish']} {r['product']} {unit_label(r['size'], r['unit'])}"


def money(cents: int | None, currency: str = "USD") -> str:
    if cents is None:
        return ""
    sym = {"USD": "$", "GBP": "£"}.get(currency, "")
    return f"{sym}{cents / 100:,.2f}"


def plural(n: int, word: str, many: str | None = None) -> str:
    return f"{n} {word if n == 1 else (many or word + 's')}"


def latest_prices(con: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """Current price per matched product and shop, from each listing's latest observation."""
    out: dict[str, dict[str, int]] = {}
    for r in con.execute("""
        SELECT l.product_sku, l.source, o.price_cents FROM listings l
        JOIN observations o ON o.listing_id = l.id AND o.run_id = (
            SELECT MAX(run_id) FROM observations WHERE listing_id = l.id AND price_cents IS NOT NULL)
        WHERE l.active = 1 AND l.product_sku IS NOT NULL"""):
        shop = out.setdefault(r["product_sku"], {})
        if r["source"] not in shop or r["price_cents"] < shop[r["source"]]:
            shop[r["source"]] = r["price_cents"]
    return out


def build_report(con: sqlite3.Connection, hours: int = 24) -> dict:
    last = con.execute("SELECT * FROM runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    if last is None:
        raise SystemExit("no finished run yet; run `python -m pricewatch collect` first")
    end = datetime.fromisoformat(last["finished_at"])
    start = end - timedelta(hours=hours)
    runs = con.execute("SELECT * FROM runs WHERE started_at >= ? AND finished_at IS NOT NULL ORDER BY id",
                       (start.isoformat(),)).fetchall()
    run_ids = [r["id"] for r in runs] or [last["id"]]
    qmarks = ",".join("?" * len(run_ids))
    prices = latest_prices(con)
    rows = con.execute(f"""
        SELECT c.*, l.source, l.name AS listing_name, l.product_sku, l.currency, l.key,
               p.brand, p.finish, p.product, p.size, p.unit, p.our_price_cents, r.started_at
        FROM changes c JOIN listings l ON l.id = c.listing_id
        LEFT JOIN products p ON p.sku = l.product_sku
        JOIN runs r ON r.id = c.run_id
        WHERE c.run_id IN ({qmarks}) ORDER BY c.run_id, l.source, l.name""", run_ids).fetchall()

    sections = {k: [] for k in KINDS}
    for r in rows:
        before = round(float(r["before_value"]) * 100) if r["kind"].startswith("price") else None
        after = round(float(r["after_value"]) * 100) if r["kind"].startswith("price") else None
        item = {
            "shop": SHOP_NAMES.get(r["source"], r["source"]),
            "listing": r["listing_name"],
            "ours": product_label(r) if r["product_sku"] else None,
            "our_sku": r["product_sku"],
            "our_price": money(r["our_price_cents"]),
            "before": money(before, r["currency"]) if before is not None else (r["before_value"] or ""),
            "after": money(after, r["currency"]) if after is not None else (r["after_value"] or ""),
            "pct": round((after - before) / before * 100, 1) if before and after else None,
            "when": r["started_at"][11:16],
            "undercuts": False,
        }
        if r["kind"] == "new":
            item["after"] = money(round(float(r["after_value"]) * 100), r["currency"]) if r["after_value"] else ""
        if r["kind"] == "removed":
            item["before"] = money(round(float(r["before_value"]) * 100), r["currency"]) if r["before_value"] else ""
        if r["kind"] == "price_down" and r["our_price_cents"] and after is not None and after < r["our_price_cents"]:
            item["undercuts"] = True
        sections[r["kind"]].append(item)
    sections["price_up"].sort(key=lambda x: -(x["pct"] or 0))
    sections["price_down"].sort(key=lambda x: x["pct"] or 0)

    # checks: the latest run in full, plus every problem in the window
    checks = [dict(c) for c in con.execute("SELECT * FROM checks WHERE run_id = ? ORDER BY id", (last["id"],))]
    for c in checks:
        c["shop"] = SHOP_NAMES.get(c["source"], c["source"])
    issues = [dict(i) | {"shop": SHOP_NAMES.get(i["source"], i["source"]),
                         "when": next((r["started_at"][11:16] for r in runs if r["id"] == i["run_id"]), "")}
              for i in con.execute(f"SELECT * FROM issues WHERE run_id IN ({qmarks}) ORDER BY run_id, id", run_ids)]
    failed_checks = con.execute(
        f"SELECT COUNT(*) FROM checks WHERE run_id IN ({qmarks}) AND status != 'ok'", run_ids).fetchone()[0]
    total_checks = con.execute(f"SELECT COUNT(*) FROM checks WHERE run_id IN ({qmarks})", run_ids).fetchone()[0]

    # where a competitor is now below our price, among matched products
    cheaper = 0
    our = {r["sku"]: r["our_price_cents"] for r in con.execute("SELECT sku, our_price_cents FROM products")}
    for sku, shops in prices.items():
        if sku in our and min(shops.values()) < our[sku]:
            cheaper += 1
    matched = con.execute("SELECT COUNT(DISTINCT product_sku) FROM listings WHERE active=1 AND product_sku IS NOT NULL").fetchone()[0]
    unmatched = con.execute("SELECT COUNT(*) FROM listings WHERE active=1 AND product_sku IS NULL AND source != 'books'").fetchone()[0]
    watched = con.execute("SELECT COUNT(*) FROM listings WHERE active=1").fetchone()[0]

    n = {k: len(v) for k, v in sections.items()}
    undercut = sum(1 for x in sections["price_down"] if x["undercuts"])
    summary = [
        f"{plural(len(runs), 'run')} in the last {hours} hours checked {plural(watched, 'listing')} "
        f"across {plural(len({c['source'] for c in checks}), 'shop')}.",
        f"{plural(n['price_up'], 'price')} went up and {n['price_down']} went down"
        + (f"; {plural(undercut, 'cut')} took a competitor below our price." if undercut else "."),
        f"{plural(n['sold_out'], 'listing')} sold out and {n['back_in_stock']} came back. "
        f"{plural(n['new'], 'new listing')}, {n['removed']} removed.",
        (f"{plural(failed_checks, 'check')} of {total_checks} did not finish cleanly; details are at the end."
         if failed_checks else f"All {total_checks} checks finished cleanly."),
    ]
    return {
        "generated_at": now_iso(),
        "window_start": f"{start.day} {start:%b %Y %H:%M}",
        "window_end": f"{end.day} {end:%b %Y %H:%M} UTC",
        "date": f"{end.day} {end:%B %Y}",
        "hours": hours,
        "last_run": dict(last),
        "runs": [dict(r) for r in runs],
        "counts": n,
        "sections": sections,
        "checks": checks,
        "issues": issues,
        "failed_checks": failed_checks,
        "total_checks": total_checks,
        "summary": summary,
        "cheaper": cheaper,
        "matched": matched,
        "unmatched": unmatched,
        "watched": watched,
        "dashboard_url": os.environ.get("DASHBOARD_URL", "../dashboard/"),
    }


def env() -> Environment:
    e = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    e.filters["pctfmt"] = lambda v: "" if v is None else f"{v:+.1f}%"
    return e


def write_report(data: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(env().get_template("report.html").render(**data))
    (out_dir / "report.json").write_text(json.dumps(data, indent=1, default=str))
    # the daily email as it will look, so it can be checked in a browser too
    subject, html, text = render_email(data)
    (out_dir / "email.html").write_text(html.replace("<head>", f"<head><title>{subject}</title>", 1))
    (out_dir / "email.txt").write_text(f"Subject: {subject}\n\n{text}")


def render_email(data: dict) -> tuple[str, str, str]:
    subject = (f"Competitor prices {data['date']}: {data['counts']['price_up']} up, "
               f"{data['counts']['price_down']} down, {data['counts']['sold_out']} sold out"
               + (f", {data['failed_checks']} checks need a look" if data["failed_checks"] else ""))
    html = env().get_template("email.html").render(**data)
    text = env().get_template("email.txt").render(**data)
    return subject, html, text


def maybe_send(con: sqlite3.Connection, data: dict, force: bool, out_dir: Path) -> None:
    from pricewatch.mailer import send
    if not force:
        # daily: the first run at or after SEND_HOUR_UTC (default 7) sends, the rest of the day doesn't
        now = datetime.now(timezone.utc)
        hour = int(os.environ.get("SEND_HOUR_UTC", "7"))
        last = con.execute("SELECT created_at FROM reports WHERE kind='email' AND delivery NOT LIKE 'failed%' "
                           "ORDER BY id DESC LIMIT 1").fetchone()
        if now.hour < hour:
            print(f"email: not before {hour:02d}:00 UTC, skipping")
            return
        if last and datetime.fromisoformat(last[0]).date() == now.date():
            print("email: today's report already went out, skipping")
            return
    subject, html, text = render_email(data)
    to, delivery = send(subject, html, text, out_dir)
    con.execute("INSERT INTO reports(run_id, created_at, kind, sent_to, delivery) VALUES (?,?,?,?,?)",
                (data["last_run"]["id"], now_iso(), "email", to, delivery))
    con.commit()
    print(f"email: {delivery}")
