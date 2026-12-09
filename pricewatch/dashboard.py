"""Builds the dashboard: one static HTML page with the data inside, plus CSV and XLSX exports.
Static on purpose: it can sit on GitHub Pages, S3 or a shared folder with no server to look after."""
from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from pricewatch.db import now_iso
from pricewatch.report import SHOP_NAMES, product_label, TEMPLATES

SHOPS = ["kettlewick", "panfield", "copperlane"]


def gather(con: sqlite3.Connection) -> dict:
    runs = [dict(r) for r in con.execute("SELECT * FROM runs WHERE finished_at IS NOT NULL ORDER BY id")]
    run_time = {r["id"]: r["started_at"] for r in runs}
    products = {r["sku"]: dict(r) | {"label": product_label(r), "shops": {}, "history": {}}
                for r in con.execute("SELECT * FROM products")}
    listings = {r["id"]: dict(r) for r in con.execute("SELECT * FROM listings")}
    # history: only the points where something changed, per listing
    hist: dict[int, list] = {}
    for o in con.execute("SELECT run_id, listing_id, price_cents, in_stock FROM observations "
                         "WHERE price_cents IS NOT NULL ORDER BY listing_id, run_id"):
        pts = hist.setdefault(o["listing_id"], [])
        point = [o["run_id"], o["price_cents"], o["in_stock"]]
        if not pts or pts[-1][1:] != point[1:]:
            pts.append(point)
        else:
            pts[-1].append(o["run_id"])  # marks the last run the value was seen
    last_seen = {}
    for o in con.execute("SELECT listing_id, MAX(run_id) r FROM observations WHERE price_cents IS NOT NULL GROUP BY listing_id"):
        last_seen[o["listing_id"]] = o["r"]
    for lid, l in listings.items():
        sku = l["product_sku"]
        if not sku or sku not in products or l["source"] not in SHOPS:
            continue
        pts = hist.get(lid, [])
        series = [[run_time[p[0]], p[1] / 100, p[2]] for p in pts if p[0] in run_time]
        if lid in last_seen and last_seen[lid] in run_time and series:
            series.append([run_time[last_seen[lid]], pts[-1][1] / 100, pts[-1][2]])
        shop = products[sku]["shops"]
        current = pts[-1] if pts else None
        if l["active"] and current:
            shop[l["source"]] = {"price": current[1] / 100, "in_stock": current[2], "name": l["name"],
                                 "rule": l["match_rule"], "url": l["url"]}
        products[sku]["history"][l["source"]] = series
    cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()
    changes = []
    for c in con.execute("""SELECT c.*, l.source, l.name, l.product_sku, r.started_at FROM changes c
                            JOIN listings l ON l.id = c.listing_id JOIN runs r ON r.id = c.run_id
                            ORDER BY c.id DESC LIMIT 5000"""):
        changes.append({"when": c["started_at"], "run": c["run_id"], "shop": SHOP_NAMES.get(c["source"], c["source"]),
                        "source": c["source"], "kind": c["kind"], "listing": c["name"], "sku": c["product_sku"] or "",
                        "before": c["before_value"] or "", "after": c["after_value"] or ""})
    changed_recent = {c["sku"] for c in changes if c["when"] >= cutoff and c["sku"]}
    out_products = []
    for p in products.values():
        prices = [s["price"] for s in p["shops"].values() if s["price"] is not None]
        ours = p["our_price_cents"] / 100
        out_products.append({
            "sku": p["sku"], "label": p["label"], "brand": p["brand"], "category": p["category"], "model": p["model"],
            "ours": ours, "shops": p["shops"], "history": p["history"],
            "cheapest": min(prices) if prices else None,
            "gap": round((min(prices) - ours) / ours * 100, 1) if prices else None,
            "changed": p["sku"] in changed_recent,
        })
    out_products.sort(key=lambda x: x["sku"])
    review = [{"shop": SHOP_NAMES.get(l["source"], l["source"]), "key": l["key"], "listing": l["name"],
               "status": "unmatched" if not l["product_sku"] else "check",
               "suggested": l["product_sku"] or "", "rule": l["match_rule"] or ""}
              for l in listings.values() if l["active"] and l["source"] in SHOPS
              and (not l["product_sku"] or (l["match_rule"] or "").startswith("close name"))]
    review.sort(key=lambda r: (r["status"], r["shop"], r["listing"]))
    checks = {}
    for c in con.execute("SELECT * FROM checks ORDER BY id"):
        checks.setdefault(c["run_id"], []).append(dict(c) | {"shop": SHOP_NAMES.get(c["source"], c["source"])})
    issues = {}
    for i in con.execute("SELECT * FROM issues ORDER BY id"):
        issues.setdefault(i["run_id"], []).append({"shop": SHOP_NAMES.get(i["source"], i["source"]), "detail": i["detail"]})
    change_counts = {}
    for c in con.execute("SELECT run_id, COUNT(*) n FROM changes GROUP BY run_id"):
        change_counts[c["run_id"]] = c["n"]
    runs_out = [r | {"checks": checks.get(r["id"], []), "issues": issues.get(r["id"], []),
                     "changes": change_counts.get(r["id"], 0)} for r in reversed(runs)]
    rule_counts = {}
    for l in listings.values():
        if l["active"] and l["source"] in SHOPS:
            rule = (l["match_rule"] or "none").split(":")[0]
            rule_counts[rule] = rule_counts.get(rule, 0) + 1
    return {"generated_at": now_iso(), "products": out_products, "changes": changes, "review": review,
            "runs": runs_out, "shops": {s: SHOP_NAMES[s] for s in SHOPS}, "rule_counts": rule_counts}


def write_exports(data: dict, out: Path) -> None:
    # CSV: one row per product and shop, current prices
    with open(out / "prices.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["our_sku", "product", "brand", "category", "our_price", "shop", "shop_listing", "shop_price",
                    "in_stock", "match_rule"])
        for p in data["products"]:
            for s, v in p["shops"].items():
                w.writerow([p["sku"], p["label"], p["brand"], p["category"], f"{p['ours']:.2f}", data["shops"][s],
                            v["name"], f"{v['price']:.2f}", "yes" if v["in_stock"] else "no", v["rule"]])
    with open(out / "changes.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time_utc", "run", "shop", "change", "listing", "our_sku", "before", "after"])
        for c in data["changes"]:
            w.writerow([c["when"], c["run"], c["shop"], c["kind"], c["listing"], c["sku"], c["before"], c["after"]])
    wb = Workbook()
    bold = Font(bold=True)

    def sheet(ws, header, rows, widths):
        ws.append(header)
        for c in ws[1]:
            c.font = bold
        for r in rows:
            ws.append(r)
        ws.freeze_panes = "A2"
        for i, wdt in enumerate(widths, start=1):
            ws.column_dimensions[get_column_letter(i)].width = wdt

    ws = wb.active
    ws.title = "Current prices"
    sheet(ws, ["Our SKU", "Product", "Brand", "Category", "Our price"] + [data["shops"][s] for s in SHOPS] +
          ["Cheapest", "Gap vs ours %"],
          [[p["sku"], p["label"], p["brand"], p["category"], p["ours"]] +
           [p["shops"].get(s, {}).get("price") for s in SHOPS] + [p["cheapest"], p["gap"]] for p in data["products"]],
          [10, 44, 14, 16, 10, 12, 12, 12, 10, 14])
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=9):
        for c in row:
            c.number_format = '"$"#,##0.00'
    ws = wb.create_sheet("Price history")
    rows = []
    for p in data["products"]:
        for s, series in p["history"].items():
            for when, price, stock in series:
                rows.append([p["sku"], p["label"], data["shops"][s], when, price, "yes" if stock else "no"])
    sheet(ws, ["Our SKU", "Product", "Shop", "Seen at (UTC)", "Price", "In stock"], rows, [10, 44, 12, 22, 10, 9])
    ws = wb.create_sheet("Changes")
    sheet(ws, ["Time (UTC)", "Run", "Shop", "Change", "Listing", "Our SKU", "Before", "After"],
          [[c["when"], c["run"], c["shop"], c["kind"], c["listing"], c["sku"], c["before"], c["after"]] for c in data["changes"]],
          [22, 6, 12, 14, 50, 10, 12, 12])
    ws = wb.create_sheet("Needs review")
    sheet(ws, ["Shop", "Shop key", "Listing", "Status", "Suggested SKU", "Why"],
          [[r["shop"], r["key"], r["listing"], r["status"], r["suggested"], r["rule"]] for r in data["review"]],
          [12, 10, 46, 10, 13, 60])
    ws = wb.create_sheet("Runs")
    sheet(ws, ["Run", "Started (UTC)", "Finished (UTC)", "Trigger", "Status", "Shop round", "Changes", "Problems"],
          [[r["id"], r["started_at"], r["finished_at"], r["trigger"], r["status"], r["shop_round"], r["changes"],
            "; ".join(f"{i['shop']}: {i['detail']}" for i in r["issues"])] for r in data["runs"]],
          [6, 22, 22, 10, 9, 10, 9, 90])
    wb.properties.creator = "pricewatch"
    wb.properties.lastModifiedBy = "pricewatch"
    wb.save(out / "prices.xlsx")


def build_dashboard(con: sqlite3.Connection, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    data = gather(con)
    write_exports(data, out)
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=False)
    payload = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    (out / "index.html").write_text(env.get_template("dashboard.html").render(data_json=payload))
