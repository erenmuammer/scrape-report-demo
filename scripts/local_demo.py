"""Runs the whole thing on your machine: the three demo shops, several collection rounds
with changes in between, the report, the email and the dashboard.

    python scripts/local_demo.py              6 rounds, then keep serving on http://127.0.0.1:8801
    python scripts/local_demo.py --rounds 3 --no-serve
"""
from __future__ import annotations

import argparse
import functools
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shops import copperlane  # noqa: E402

PY = sys.executable
print = functools.partial(print, flush=True)  # keep our lines in order with the subprocess output


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(directory: Path, port: int) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", port), functools.partial(QuietHandler, directory=str(directory)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def sh(*args: str) -> None:
    subprocess.run([PY, *args], cwd=ROOT, check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--no-serve", action="store_true")
    ap.add_argument("--keep", action="store_true", help="keep the existing database and shop state")
    args = ap.parse_args()

    os.environ.setdefault("SHOP_BASE", "http://127.0.0.1:8801")
    os.environ.setdefault("COPPERLANE_BASE", "http://127.0.0.1:8803")
    os.environ.setdefault("DASHBOARD_URL", "http://127.0.0.1:8801/dashboard/")
    db = Path(os.environ.get("PRICEWATCH_DB", ROOT / "data" / "pricewatch.db"))
    if not args.keep:
        db.unlink(missing_ok=True)
        shutil.rmtree(ROOT / "out" / "mail", ignore_errors=True)
        sh("-m", "shops.state", "init")
    sh("-m", "shops.build")
    (ROOT / "site").mkdir(exist_ok=True)
    serve(ROOT / "site", 8801)
    cl = ThreadingHTTPServer(("127.0.0.1", 8803), copperlane.Handler)
    threading.Thread(target=cl.serve_forever, daemon=True).start()
    print("demo shops on http://127.0.0.1:8801 (Kettlewick, Panfield) and http://127.0.0.1:8803 (Copperlane)\n")

    for i in range(args.rounds):
        if i > 0 or args.keep:
            sh("-m", "shops.state", "tick")
            sh("-m", "shops.build")
        print(f"\n== collection round {i + 1} of {args.rounds}")
        sh("-m", "pricewatch", "collect", "--trigger", "demo")
        time.sleep(1)
    print()
    sh("-m", "pricewatch", "report", "--send")
    sh("-m", "pricewatch", "dashboard")
    sh("-m", "pricewatch", "status", "-n", "3")
    if args.no_serve:
        return
    print("\nDashboard: http://127.0.0.1:8801/dashboard/\nReport:    http://127.0.0.1:8801/report/\n"
          "Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
