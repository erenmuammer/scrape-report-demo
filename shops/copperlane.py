"""Copperlane Kitchen, the third demo shop: a tiny server that pushes back.

    python -m shops.copperlane --port 8803

- Allows about one request per second per client. Faster than that gets HTTP 429
  with a Retry-After header.
- Fails at random with HTTP 503 on roughly 7% of requests, like an overloaded shop.
- Every fourth round of shop changes, page 3 returns HTTP 500 no matter how often
  it is retried, so the report has a real failed check to show.
- Publishes robots.txt with a crawl delay.
It reads state/shops.json on every request, so a tick shows up without a restart.
"""
from __future__ import annotations

import argparse
import html
import json
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from shops.state import STATE_FILE

PER_PAGE = 40
RATE = 1.0          # tokens per second
BURST = 3
ERROR_RATE = 0.07

_buckets: dict[str, list[float]] = {}
_lock = threading.Lock()
_rng = random.Random()


def allow(client: str) -> bool:
    now = time.monotonic()
    with _lock:
        tokens, last = _buckets.get(client, [BURST, now])
        tokens = min(BURST, tokens + (now - last) * RATE)
        if tokens < 1:
            _buckets[client] = [tokens, now]
            return False
        _buckets[client] = [tokens - 1, now]
        return True


def page_html(n: int) -> tuple[int, str]:
    state = json.loads(STATE_FILE.read_text())
    items = [l for l in state["shops"]["copperlane"]["listings"] if l["active"]]
    pages = max(1, -(-len(items) // PER_PAGE))
    if n < 1 or n > pages:
        return 404, "<h1>Not found</h1>"
    rows = []
    for l in items[(n - 1) * PER_PAGE: n * PER_PAGE]:
        avail = "Out of Stock" if l["stock"] == 0 else f"In Stock ({l['stock']})"
        rows.append(f"<tr class=\"item\" data-sku=\"{l['sku']}\"><td class=\"name\">{html.escape(l['name'])}</td>"
                    f"<td class=\"avail\">{avail}</td><td class=\"price\">${l['price']:,.2f}</td></tr>")
    nxt = f"<a class=\"next\" href=\"/catalog?page={n+1}\">Next page</a>" if n < pages else ""
    return 200, f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Copperlane Kitchen catalog</title>
<style>body{{font:14px Verdana,sans-serif;margin:0;background:#fffaf3;color:#3a2a1a}}
.note{{background:#8a4b1f;color:#fff;padding:8px 20px;font-size:12px}}main{{padding:20px}}
table{{border-collapse:collapse;width:100%;max-width:900px}}td{{border-bottom:1px solid #e8d9c5;padding:6px 8px}}
td.price{{text-align:right;font-weight:bold}}</style></head>
<body><div class="note">Demo shop with made-up products, built for the Fernhill price watcher demo. Nothing here is for sale.</div>
<main><h1>Copperlane Kitchen</h1><p>Catalog page {n} of {pages}</p>
<table><tbody>{''.join(rows)}</tbody></table><p>{nxt}</p></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "CopperlaneDemo/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def send(self, code: int, body: str, ctype="text/html; charset=utf-8", headers=None):
        data = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/robots.txt":
            return self.send(200, "User-agent: *\nCrawl-delay: 1\nDisallow: /cart\n", "text/plain")
        if url.path in ("/", "/index.html"):
            return self.send(302, "", headers={"Location": "/catalog?page=1"})
        if url.path != "/catalog":
            return self.send(404, "<h1>Not found</h1>")
        if not allow(self.client_address[0]):
            return self.send(429, "<h1>Too many requests</h1>", headers={"Retry-After": "2"})
        if _rng.random() < ERROR_RATE:
            return self.send(503, "<h1>Service temporarily unavailable</h1>")
        n = int(parse_qs(url.query).get("page", ["1"])[0])
        # every fourth round, page 3 is broken for the whole run, so a check really fails
        if n == 3 and json.loads(STATE_FILE.read_text())["tick"] % 4 == 2:
            return self.send(500, "<h1>Internal server error</h1>")
        code, body = page_html(n)
        self.send(code, body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8803)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Copperlane demo shop on http://127.0.0.1:{args.port}/catalog?page=1")
    srv.serve_forever()


if __name__ == "__main__":
    main()
