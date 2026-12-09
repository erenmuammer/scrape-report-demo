"""Renders the two static demo shops into site/ from state/shops.json.

    python -m shops.build

Kettlewick is plain HTML with numbered pages, so a simple HTTP request is enough.
Panfield ships its catalog inside a compressed script and draws it in the browser,
so the collector needs a real browser (Playwright) to read it.
Copperlane is a small server with a rate limit, see shops/copperlane.py.
"""
from __future__ import annotations

import base64
import gzip
import html
import json
import shutil
from pathlib import Path

from shops.state import load, ROOT

SITE = ROOT / "site"
PER_PAGE_KW = 24
PER_PAGE_PF = 30

DEMO_NOTE = ("Demo shop with made-up products. It exists only so the Fernhill price watcher demo "
             "has something to collect from. Nothing here is for sale.")


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def money(v: float) -> str:
    return f"${v:,.2f}"


# ---------------------------------------------------------------- Kettlewick
KW_CSS = """
body{margin:0;font:15px/1.45 Georgia,serif;color:#222;background:#f4f6f2}
.note{background:#24452f;color:#fff;font:13px/1.4 Arial,sans-serif;padding:8px 20px}
header{padding:22px 20px 8px;max-width:1100px;margin:auto}
header h1{margin:0;font-size:30px;color:#24452f}
header p{margin:4px 0 0;color:#555}
main{max-width:1100px;margin:auto;padding:10px 20px 40px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}
article.product,div.card{background:#fff;border:1px solid #d9ded5;padding:14px}
.product-title,.card__name{font-size:16px;margin:0 0 8px}
.product-title a,.card__name a{color:#222;text-decoration:none}
.price{font:bold 18px Arial,sans-serif;color:#24452f;margin:0}
.was{font:13px Arial,sans-serif;color:#888;text-decoration:line-through;margin-left:6px}
.stock{font:13px Arial,sans-serif;margin:6px 0 0}
.stock.out{color:#a33}
.price-box{font:bold 18px Arial,sans-serif;color:#24452f}
.price-box .cur{font-size:13px;vertical-align:top}
.avail{font:12px Arial,sans-serif;display:inline-block;margin-top:6px;color:#24452f}
.avail.none{color:#a33}
nav.pages{margin:26px 0;font:14px Arial,sans-serif}
nav.pages a,nav.pages span{margin-right:10px}
"""


def kw_card_classic(l: dict) -> str:
    stock = ("<p class=\"stock out\">Out of stock</p>" if l["stock"] == 0 else
             f"<p class=\"stock\">Only {l['stock']} left</p>" if l["stock"] <= 3 else
             "<p class=\"stock\">In stock</p>")
    was = f"<span class=\"was\">{money(l['was_price'])}</span>" if l["was_price"] else ""
    return (f"<article class=\"product\" data-sku=\"{l['sku']}\">"
            f"<h2 class=\"product-title\"><a href=\"#{l['sku']}\">{esc(l['name'])}</a></h2>"
            f"<p class=\"price\">{money(l['price'])}{was}</p>{stock}</article>")


def kw_card_redesign(l: dict) -> str:
    # The "new" card: price split into currency and amount, stock as a badge.
    avail = ("<span class=\"avail none\">Sold out</span>" if l["stock"] == 0 else
             f"<span class=\"avail\">{l['stock']} available</span>")
    whole, cents = f"{l['price']:.2f}".split(".")
    return (f"<article class=\"product\" data-sku=\"{l['sku']}\">"
            f"<h2 class=\"product-title\"><a href=\"#{l['sku']}\">{esc(l['name'])}</a></h2>"
            f"<div class=\"price-box\"><span class=\"cur\">$</span><span class=\"amount\">{whole}.{cents}</span></div>"
            f"{avail}</article>")


def build_kettlewick(state: dict) -> int:
    shop = state["shops"]["kettlewick"]
    items = [l for l in shop["listings"] if l["active"]]
    card = kw_card_redesign if shop["layout"] == "redesign" else kw_card_classic
    out = SITE / "kettlewick"
    out.mkdir(parents=True, exist_ok=True)
    (out / "style.css").write_text(KW_CSS)
    pages = [items[i:i + PER_PAGE_KW] for i in range(0, len(items), PER_PAGE_KW)]
    for n, chunk in enumerate(pages, start=1):
        prev_link = (f"<a rel=\"prev\" href=\"{'index.html' if n == 2 else f'page-{n-1}.html'}\">Previous</a>"
                     if n > 1 else "")
        next_link = f"<a rel=\"next\" href=\"page-{n+1}.html\">Next</a>" if n < len(pages) else ""
        body = "\n".join(card(l) for l in chunk)
        page_html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kettlewick Cookware, page {n}</title><link rel="stylesheet" href="style.css"></head>
<body><div class="note">{DEMO_NOTE}</div>
<header><h1>Kettlewick Cookware</h1><p>All products, page {n} of {len(pages)}</p></header>
<main><div class="grid">
{body}
</div><nav class="pages">{prev_link}<span>Page {n} of {len(pages)}</span>{next_link}</nav></main>
<!-- build {state['tick']} --></body></html>"""
        name = "index.html" if n == 1 else f"page-{n}.html"
        (out / name).write_text(page_html)
    return len(items)


# ---------------------------------------------------------------- Panfield
PF_CSS = """
body{margin:0;font:14px/1.45 -apple-system,Helvetica,Arial,sans-serif;color:#1d1d1f;background:#fff}
.note{background:#111;color:#eee;font-size:13px;padding:8px 20px}
header{border-bottom:1px solid #e5e5e5;padding:18px 20px}
header h1{margin:0;font-size:22px;letter-spacing:.5px}
main{max-width:1180px;margin:auto;padding:20px}
#grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:18px}
.tile{border-top:3px solid #c2532d;padding-top:10px}
.tile .t{font-weight:600;margin:0 0 4px}
.tile .no{color:#777;font-size:12px}
.tile .p{font-size:17px;margin-top:6px}
.tile .p s{color:#999;font-size:13px;margin-left:6px}
.tile .q{font-size:12px;color:#2b6e3f}
.tile .q.zero{color:#b3261e}
#pager{margin-top:28px;display:flex;gap:12px;align-items:center}
#pager button{font:inherit;padding:6px 14px;border:1px solid #1d1d1f;background:#fff;cursor:pointer}
#pager button:disabled{opacity:.35;cursor:default}
#loading{color:#777}
"""

PF_JS = r"""
(async function () {
  const packed = "__DATA__";
  const bytes = Uint8Array.from(atob(packed), c => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  const items = JSON.parse(await new Response(stream).text());
  const per = __PER__;
  const pages = Math.max(1, Math.ceil(items.length / per));
  let page = Number(new URLSearchParams(location.search).get("page") || 1);
  const grid = document.getElementById("grid");
  const info = document.getElementById("info");
  const prev = document.getElementById("prev");
  const next = document.getElementById("next");
  function money(v) { return "$" + v.toFixed(2); }
  function draw() {
    // a short delay, like a real shop waiting on its API
    grid.innerHTML = '<p id="loading">Loading products...</p>';
    setTimeout(() => {
      grid.innerHTML = "";
      for (const it of items.slice((page - 1) * per, page * per)) {
        const d = document.createElement("div");
        d.className = "tile";
        d.dataset.id = it.id;
        d.innerHTML =
          '<p class="t"></p>' + (it.no ? '<div class="no">Item no. ' + it.no + "</div>" : "") +
          '<div class="p">' + money(it.p) + (it.w ? "<s>" + money(it.w) + "</s>" : "") + "</div>" +
          '<div class="q' + (it.q ? "" : " zero") + '">' + (it.q ? it.q + " in stock" : "Sold out") + "</div>";
        d.querySelector(".t").textContent = it.n;
        grid.appendChild(d);
      }
      info.textContent = "Page " + page + " of " + pages;
      prev.disabled = page <= 1;
      next.disabled = page >= pages;
      history.replaceState(null, "", "?page=" + page);
    }, 400 + Math.random() * 500);
  }
  prev.onclick = () => { if (page > 1) { page--; draw(); } };
  next.onclick = () => { if (page < pages) { page++; draw(); } };
  draw();
})();
"""


def build_panfield(state: dict) -> int:
    shop = state["shops"]["panfield"]
    items = [l for l in shop["listings"] if l["active"]]
    data = [{"id": l["sku"], "n": l["name"], "no": (l["model"] or "").replace("-", "") or None,
             "p": l["price"], "w": l["was_price"], "q": l["stock"]} for l in items]
    packed = base64.b64encode(gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)).decode()
    out = SITE / "panfield"
    out.mkdir(parents=True, exist_ok=True)
    (out / "style.css").write_text(PF_CSS)
    (out / "app.js").write_text(PF_JS.replace("__DATA__", packed).replace("__PER__", str(PER_PAGE_PF)))
    (out / "index.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panfield Home</title><link rel="stylesheet" href="style.css"></head>
<body><div class="note">{DEMO_NOTE}</div>
<header><h1>PANFIELD HOME</h1></header>
<main><div id="grid"></div>
<div id="pager"><button id="prev">Previous</button><span id="info"></span><button id="next">Next</button></div></main>
<script src="app.js?v={state['tick']}"></script></body></html>""")
    return len(items)


def build_index(state: dict, base_url: str = "") -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / ".nojekyll").write_text("")
    (SITE / "index.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Fernhill price watcher demo</title>
<style>body{{margin:0;background:#2b4fce;color:#fff;font:17px/1.5 Helvetica,Arial,sans-serif}}
main{{max-width:760px;margin:auto;padding:64px 24px}}h1{{font-size:40px;margin:0 0 10px}}
a{{color:#fde047}}li{{margin:8px 0}}p.small{{font-size:14px;opacity:.85}}</style></head>
<body><main><h1>Fernhill price watcher</h1>
<p>A demo of a scheduled collector that watches competitor shops, records every price and stock change,
and sends a short daily report. Fernhill Kitchen Supply and the shops below are made up.</p>
<ul>
<li><a href="dashboard/">Dashboard</a>: price history, filters, CSV and XLSX export</li>
<li><a href="report/">Latest report</a></li>
<li><a href="kettlewick/">Kettlewick Cookware</a>: demo shop, plain HTML with numbered pages</li>
<li><a href="panfield/">Panfield Home</a>: demo shop that draws its catalog in the browser</li>
</ul>
<p class="small">The third demo shop, Copperlane, is a small server with a rate limit and random errors.
It runs next to the collector on each scheduled run. Shop state: round {state['tick']}.</p>
</main></body></html>""")


def main() -> None:
    state = load()
    for d in ("kettlewick", "panfield"):
        shutil.rmtree(SITE / d, ignore_errors=True)
    kw = build_kettlewick(state)
    pf = build_panfield(state)
    build_index(state)
    print(f"site/ built for round {state['tick']}: kettlewick {kw} items "
          f"({state['shops']['kettlewick']['layout']} layout), panfield {pf} items")


if __name__ == "__main__":
    main()
