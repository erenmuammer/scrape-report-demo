"""Records the demo video from the real system and edits it to 60 seconds.

    python marketing/tools/record.py            record every shot, then edit
    python marketing/tools/record.py --edit     only edit the clips already recorded

Before recording: the local demo shops must be running (python scripts/local_demo.py --rounds 3 --no-serve
leaves state behind; the recorder starts the shop servers itself) and the live site must have a few runs.
Every page shown is the real page; every command really runs. The only editing is cutting,
speeding up waiting, and plain captions."""
from __future__ import annotations

import argparse
import functools
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "marketing" / "work"
CLIPS = WORK / "clips"
OUT = ROOT / "marketing" / "scrape-report-demo.mp4"
LIVE = os.environ.get("LIVE_BASE", "https://erenmuammer.github.io/scrape-report-demo")
W, H = 1920, 1080

CAPTION_JS = """(t) => {
  let c = document.getElementById('__cap');
  if (!c) {
    c = document.createElement('div'); c.id = '__cap';
    c.style.cssText = 'position:fixed;left:50%;bottom:34px;transform:translateX(-50%);max-width:1150px;' +
      'background:rgba(17,24,39,.92);color:#fff;font:23px/1.35 "Helvetica Neue",Helvetica,Arial,sans-serif;' +
      'padding:16px 26px;border-radius:6px;text-align:center;z-index:99999;pointer-events:none';
    document.body.appendChild(c);
  }
  c.textContent = t || ''; c.style.display = t ? 'block' : 'none';
}"""

# (clip file, speed, trim start seconds, keep seconds) filled in while recording
plan: list[dict] = []


def browser_launch(pw):
    exe = os.environ.get("PLAYWRIGHT_EXECUTABLE") or None
    return pw.chromium.launch(executable_path=exe)


class Clip:
    """One recorded shot. The video starts when the page opens; `mark()` sets where the cut begins."""

    def __init__(self, browser, name: str, speed: float = 1.0):
        self.name, self.speed = name, speed
        self.ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(CLIPS / name),
                                       record_video_size={"width": W, "height": H}, accept_downloads=True)
        # pages are shown at 133% so text reads at video size (the title cards are drawn at full size)
        self.ctx.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
            if (!location.pathname.includes('cover.html')) document.documentElement.style.zoom = '1.3333'; });""")
        self.page = self.ctx.new_page()
        self.t0 = time.monotonic()
        self.start = 0.0

    def mark(self):
        self.start = time.monotonic() - self.t0

    def caption(self, text):
        self.page.evaluate(CAPTION_JS, text)

    def close(self):
        end = time.monotonic() - self.t0
        path = Path(self.page.video.path())
        self.ctx.close()
        final = CLIPS / f"{self.name}.webm"
        shutil.move(path, final)
        shutil.rmtree(CLIPS / self.name, ignore_errors=True)
        plan.append({"file": final.name, "speed": self.speed, "start": round(self.start, 2),
                     "length": round(end - self.start - 0.2, 2)})


def smooth_scroll(page, dy, steps=40, pause=0.025):
    for _ in range(steps):
        page.mouse.wheel(0, dy / steps)
        time.sleep(pause)


def serve_static(directory: Path, port: int):
    h = functools.partial(SimpleHTTPRequestHandler, directory=str(directory))
    h.log_message = lambda *a: None
    srv = ThreadingHTTPServer(("127.0.0.1", port), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def record():
    shutil.rmtree(CLIPS, ignore_errors=True)
    CLIPS.mkdir(parents=True)
    sys.path.insert(0, str(ROOT))
    from shops import copperlane
    serve_static(ROOT / "site", 8801)
    cl = ThreadingHTTPServer(("127.0.0.1", 8803), copperlane.Handler)
    threading.Thread(target=cl.serve_forever, daemon=True).start()
    term = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(HERE / "term_server.py"), "--port", "8810"])
    serve_static(ROOT / "marketing", 8811)
    time.sleep(1)
    try:
        with sync_playwright() as pw:
            b = browser_launch(pw)

            # 1. cover
            c = Clip(b, "01-cover")
            c.page.goto("http://127.0.0.1:8811/tools/cover.html?video=1")
            time.sleep(0.8); c.mark(); time.sleep(4.6)
            c.close()

            # 2. the live demo shops
            c = Clip(b, "02-shops")
            c.page.goto(f"{LIVE}/kettlewick/", wait_until="networkidle")
            time.sleep(0.6); c.mark()
            c.caption("Three made-up competitor shops. This one is plain HTML with numbered pages.")
            time.sleep(1.2); smooth_scroll(c.page, 700); time.sleep(1.4)
            c.page.goto(f"{LIVE}/panfield/")
            c.caption("This one draws its catalog with JavaScript, so the collector reads it with a real browser.")
            c.page.wait_for_selector(".tile"); time.sleep(1.4)
            c.page.click("#next"); time.sleep(2.2)
            c.close()

            # 3. a real collection run in the terminal (local copy of the shops, round with a layout change)
            c = Clip(b, "03-terminal", speed=1.6)
            c.page.goto("http://127.0.0.1:8810/?title=Collecting%20from%20the%20three%20demo%20shops")
            time.sleep(0.6); c.mark()
            c.page.evaluate("t => term.caption(t)", "Every hour: polite requests, retries with backoff, a browser only where needed.")
            c.page.evaluate("t => term.type(t)", "python -m pricewatch collect")
            time.sleep(0.4)
            c.page.evaluate("t => term.run(t)", "python -m pricewatch collect")
            c.page.evaluate("t => term.caption(t)", "One shop changed its layout. The broken selector is reported, not skipped.")
            c.page.evaluate("t => term.type(t)", "python -m pricewatch status -n 1")
            time.sleep(0.3)
            c.page.evaluate("t => term.run(t)", "python -m pricewatch status -n 1")
            time.sleep(3.5)
            c.close()

            # 4. the live dashboard
            c = Clip(b, "04-dashboard")
            c.page.goto(f"{LIVE}/dashboard/", wait_until="networkidle")
            time.sleep(0.8); c.mark()
            c.caption("Every price and stock change is stored with before and after.")
            box = c.page.locator("#hit").bounding_box()
            for i in range(0, 41):
                c.page.mouse.move(box["x"] + box["width"] * (0.15 + 0.8 * i / 40), box["y"] + box["height"] * 0.5)
                time.sleep(0.05)
            time.sleep(0.6)
            c.caption("Filter to the products a competitor sells for less, then export.")
            c.page.click("#f-cheaper"); time.sleep(1.0)
            smooth_scroll(c.page, 420); time.sleep(0.8)
            c.page.locator("#t-products tr.row").nth(2).click(); time.sleep(0.6)
            smooth_scroll(c.page, -420); time.sleep(1.4)
            with c.page.expect_download():
                c.page.click("text=Download XLSX")
            time.sleep(1.2)
            c.page.click("nav.tabs button[data-tab=review]")
            c.caption("Listings the matching rules could not place wait here for a person.")
            time.sleep(2.6)
            c.close()

            # 5. the live report and email
            c = Clip(b, "05-report")
            c.page.goto(f"{LIVE}/report/", wait_until="networkidle")
            time.sleep(0.6); c.mark()
            c.caption("A daily report: what went up, down, sold out, new and removed.")
            time.sleep(2.0)
            c.page.evaluate("document.querySelector('h2:last-of-type') && 0")
            target = c.page.evaluate("() => { const h = [...document.querySelectorAll('h2')].find(e => e.textContent.startsWith('Checks')); return h ? h.getBoundingClientRect().top + scrollY - 80 : 3000; }")
            smooth_scroll(c.page, target, steps=70, pause=0.02)
            c.caption("And which checks failed, so nothing goes missing quietly.")
            time.sleep(2.6)
            c.page.goto(f"{LIVE}/report/email.html", wait_until="networkidle")
            c.caption("The same numbers go out as a short email once a day.")
            time.sleep(2.6)
            c.close()

            # 6. end card
            c = Clip(b, "06-end")
            c.page.goto("http://127.0.0.1:8811/tools/cover.html?end=1")
            time.sleep(0.8); c.mark(); time.sleep(3.6)
            c.close()
            b.close()
    finally:
        term.terminate()
    (WORK / "plan.json").write_text(json.dumps(plan, indent=1))


def edit(target: float = 60.0):
    plan_ = json.loads((WORK / "plan.json").read_text())
    total = sum(p["length"] / p["speed"] for p in plan_)
    print(f"raw edit length {total:.1f}s, target {target}s")
    # spread the difference over the clips that are not cards
    flexible = [p for p in plan_ if not p["file"].startswith(("01", "06"))]
    fixed = sum(p["length"] / p["speed"] for p in plan_ if p not in flexible)
    flex_len = sum(p["length"] / p["speed"] for p in flexible)
    factor = flex_len / max(0.1, (target - fixed))
    parts = []
    for i, p in enumerate(plan_):
        speed = p["speed"] * (factor if p in flexible else 1.0)
        dur = p["length"] / speed
        part = WORK / f"part{i}.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(p["start"]), "-t", str(p["length"]),
                        "-i", str(CLIPS / p["file"]), "-an",
                        "-vf", f"setpts=PTS/{speed},fps=30,scale={W}:{H},format=yuv420p",
                        "-c:v", "libx264", "-crf", "18", "-preset", "medium", str(part)], check=True)
        parts.append(part)
        print(f"  {p['file']}: {p['length']:.1f}s at {speed:.2f}x -> {dur:.1f}s")
    lst = WORK / "parts.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-t", str(target), "-c:v", "libx264", "-crf", "21", "-preset", "slow", "-pix_fmt", "yuv420p",
                    "-r", "30", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
                    "-movflags", "+faststart", str(WORK / "joined.mp4")], check=True)
    # drop the encoder's info block and tags so the file carries no tool names
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(WORK / "joined.mp4"), "-c", "copy",
                    "-bsf:v", "filter_units=remove_types=6", "-map_metadata", "-1", "-map_metadata:s:v", "-1",
                    "-fflags", "+bitexact", "-flags:v", "+bitexact", "-movflags", "+faststart", str(OUT)], check=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--edit", action="store_true")
    a = ap.parse_args()
    if not a.edit:
        record()
    edit()
