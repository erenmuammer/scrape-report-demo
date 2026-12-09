"""A terminal-looking page for screen recordings. Commands typed into it really run in the
project folder and their output streams in as it is produced; nothing is pre-written.

    python marketing/tools/term_server.py --port 8810
    open http://127.0.0.1:8810/?title=...

POST /run with the command line as the body runs it (only commands starting with
'python -m pricewatch', 'python -m shops', 'python scripts/' or 'make ' are accepted)."""
from __future__ import annotations

import argparse
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGE = (Path(__file__).parent / "term.html").read_text()
ALLOWED = ("python -m pricewatch", "python -m shops", "python scripts/", "make ")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        body = PAGE.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        cmd = self.rfile.read(int(self.headers["Content-Length"])).decode().strip()
        if not cmd.startswith(ALLOWED):
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        real = cmd.replace("python ", str(ROOT / ".venv/bin/python") + " ", 1)
        p = subprocess.Popen(real, shell=True, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for line in iter(p.stdout.readline, b""):
            self.wfile.write(line)
            self.wfile.flush()
        p.wait()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8810)
    a = ap.parse_args()
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
