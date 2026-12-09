"""Command line.

    python -m pricewatch run        collect, build the report and dashboard, send the email when due
    python -m pricewatch collect    only collect
    python -m pricewatch report     rebuild the report (and send it with --send)
    python -m pricewatch dashboard  rebuild the dashboard and the CSV/XLSX exports
    python -m pricewatch status     last runs and checks, in the terminal
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from pricewatch import db
from pricewatch.sources import load_env, load_sources

ROOT = Path(__file__).resolve().parent.parent


def paths():
    return {
        "db": Path(os.environ.get("PRICEWATCH_DB", ROOT / "data" / "pricewatch.db")),
        "sources": ROOT / "sources.yaml",
        "catalog": ROOT / "data" / "our_catalog.csv",
        "overrides": ROOT / "data" / "match_overrides.csv",
        "out": Path(os.environ.get("PRICEWATCH_OUT", ROOT / "site")),
    }


def cmd_collect(args, p, con):
    from pricewatch.collector import run
    db.load_products(con, p["catalog"])
    sources = load_sources(p["sources"])
    if args.only:
        sources = [s for s in sources if s["id"] in args.only.split(",")]
    print(f"run started, {len(sources)} sources")
    run_id = run(con, sources, args.trigger, p["overrides"])
    r = con.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    print(f"run {run_id} finished: {r['status']} (shop round {r['shop_round']})")
    return run_id


def cmd_report(args, p, con):
    from pricewatch.report import build_report, write_report, maybe_send
    data = build_report(con, hours=args.hours)
    write_report(data, p["out"] / "report")
    print(f"report: {p['out'] / 'report' / 'index.html'}")
    if args.send or args.daily:
        maybe_send(con, data, force=args.send, out_dir=ROOT / "out")


def cmd_dashboard(args, p, con):
    from pricewatch.dashboard import build_dashboard
    build_dashboard(con, p["out"] / "dashboard")
    print(f"dashboard: {p['out'] / 'dashboard' / 'index.html'}")


def cmd_status(args, p, con):
    for r in con.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (args.n,)):
        print(f"run {r['id']:>3}  {r['started_at']}  {r['trigger']:<8} {r['status']:<8} shop round {r['shop_round']}")
        for c in con.execute("SELECT * FROM checks WHERE run_id=?", (r["id"],)):
            print(f"         {c['source']:<11} {c['method']:<7} {c['status']:<8} {c['items']:>4} items  "
                  f"{c['pages_ok']} pages ok, {c['pages_failed']} failed, {c['requests']} requests, {c['retries']} retries")
        for i in con.execute("SELECT * FROM issues WHERE run_id=?", (r["id"],)):
            print(f"         ! {i['source']}: {i['detail']}")


def main(argv=None):
    load_env(ROOT / ".env")
    ap = argparse.ArgumentParser(prog="pricewatch")
    ap.add_argument("-v", action="store_true", help="log every request")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "collect"):
        s = sub.add_parser(name)
        s.add_argument("--trigger", default="manual")
        s.add_argument("--only", help="comma separated source ids")
        s.add_argument("--hours", type=int, default=24)
        s.add_argument("--send", action="store_true", help="send the email now")
        s.add_argument("--daily", action="store_true", help="send the email if none went out in the last 20 hours")
    s = sub.add_parser("report")
    s.add_argument("--hours", type=int, default=24)
    s.add_argument("--send", action="store_true")
    s.add_argument("--daily", action="store_true")
    sub.add_parser("dashboard")
    s = sub.add_parser("status")
    s.add_argument("-n", type=int, default=5)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.v else logging.WARNING, format="%(asctime)s %(name)s %(message)s")
    p = paths()
    con = db.connect(p["db"])
    if args.cmd == "collect":
        cmd_collect(args, p, con)
    elif args.cmd == "run":
        cmd_collect(args, p, con)
        cmd_report(args, p, con)
        cmd_dashboard(args, p, con)
    elif args.cmd == "report":
        cmd_report(args, p, con)
    elif args.cmd == "dashboard":
        cmd_dashboard(args, p, con)
    elif args.cmd == "status":
        cmd_status(args, p, con)


if __name__ == "__main__":
    sys.exit(main())
