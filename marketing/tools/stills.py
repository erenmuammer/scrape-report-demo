"""Gallery images (1600 x 1200, 4:3) captured from the real system, plus the cover.

    python marketing/tools/stills.py

Dashboard, report, email and runs come from the live site. The terminal shots run real
commands against the local copy (the shop round set up for the layout change)."""
from __future__ import annotations

import functools
import os
import subprocess
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
IMG = ROOT / "marketing" / "images"
LIVE = os.environ.get("LIVE_BASE", "https://erenmuammer.github.io/scrape-report-demo")


def serve(directory: Path, port: int):
    h = functools.partial(SimpleHTTPRequestHandler, directory=str(directory))
    h.log_message = lambda *a: None
    srv = ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


def strip(path: Path):
    """Re-encode through ffmpeg with no metadata, so no tool names or text chunks remain."""
    tmp = path.with_suffix(".tmp.png")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(path), "-map_metadata", "-1",
                    "-fflags", "+bitexact", "-flags", "+bitexact", str(tmp)], check=True)
    tmp.replace(path)


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    serve(ROOT / "marketing", 8811)
    # the local copy of the shops, for the terminal shot that collects from them
    import sys
    sys.path.insert(0, str(ROOT))
    from shops import copperlane
    serve(ROOT / "site", 8801)
    cl = ThreadingHTTPServer(("127.0.0.1", 8803), copperlane.Handler)
    threading.Thread(target=cl.serve_forever, daemon=True).start()
    term = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(HERE / "term_server.py"), "--port", "8810"])
    time.sleep(1)
    shots = []
    try:
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path=os.environ.get("PLAYWRIGHT_EXECUTABLE") or None)

            def page(w=1280, h=960, scale=1.25):
                return b.new_page(viewport={"width": w, "height": h}, device_scale_factor=scale)

            p = page(1600, 1200, 1)
            p.goto("http://127.0.0.1:8811/tools/cover.html"); time.sleep(0.8)
            p.screenshot(path=IMG / "01-cover.png"); shots.append("01-cover.png"); p.close()

            p = page()
            p.goto(f"{LIVE}/dashboard/", wait_until="networkidle"); time.sleep(1)
            box = p.locator("#hit").bounding_box()
            if box:
                p.mouse.move(box["x"] + box["width"] * 0.72, box["y"] + box["height"] * 0.5); time.sleep(0.4)
            p.screenshot(path=IMG / "02-dashboard.png"); shots.append("02-dashboard.png"); p.close()

            p = page()
            p.goto(f"{LIVE}/report/", wait_until="networkidle"); time.sleep(0.8)
            p.screenshot(path=IMG / "03-report.png"); shots.append("03-report.png"); p.close()

            p = page()
            p.goto(f"{LIVE}/dashboard/", wait_until="networkidle")
            p.click("nav.tabs button[data-tab=runs]"); time.sleep(0.6)
            p.screenshot(path=IMG / "04-run-log.png"); shots.append("04-run-log.png"); p.close()

            p = page(1280, 960, 1.25)
            p.goto("http://127.0.0.1:8810/?title=One%20shop%20changed%20its%20product%20cards.%20The%20run%20says%20so.")
            p.evaluate("t => term.type(t)", "python -m pricewatch collect")
            p.evaluate("t => term.run(t)", "python -m pricewatch collect")
            p.evaluate("t => term.type(t)", "python -m pricewatch status -n 1")
            p.evaluate("t => term.run(t)", "python -m pricewatch status -n 1")
            time.sleep(0.3)
            p.screenshot(path=IMG / "05-layout-change.png"); shots.append("05-layout-change.png"); p.close()

            p = page(1280, 960, 1.25)
            p.goto("http://127.0.0.1:8810/?title=Matching%20checked%20against%20the%20shops'%20hidden%20truth")
            p.evaluate("t => term.type(t)", "python scripts/check_matching.py")
            p.evaluate("t => term.run(t)", "python scripts/check_matching.py")
            time.sleep(0.3)
            p.screenshot(path=IMG / "06-matching.png"); shots.append("06-matching.png"); p.close()

            p = page()
            p.goto(f"{LIVE}/report/email.html", wait_until="networkidle"); time.sleep(0.5)
            p.screenshot(path=IMG / "07-email.png"); shots.append("07-email.png"); p.close()
            b.close()
    finally:
        term.terminate()
    for s in shots:
        strip(IMG / s)
        print("wrote", IMG / s)


if __name__ == "__main__":
    main()
