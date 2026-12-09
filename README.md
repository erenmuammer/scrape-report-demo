# Competitor price watcher demo

A scheduled data collector, shown on three competitor shops I built for the
purpose. Each run stores every price and stock change with the value before and
after, matches their listings to the retailer's own catalog, and
sends a short daily report. There is a dashboard with price history, filters
and CSV/XLSX export.

None of the businesses here exist. Fernhill Kitchen Supply (the retailer) and
the three shops it watches (Kettlewick, Panfield, Copperlane) are made up, and so
are their products and prices. I built the shops myself so the demo never touches
a real company's site, and a script changes their prices, stock and listings
between runs so the collector has real changes to find.

Live, published by the collector's runs on GitHub Actions:

- Dashboard: https://erenmuammer.github.io/scrape-report-demo/dashboard/
- Latest report: https://erenmuammer.github.io/scrape-report-demo/report/
- The daily email as it renders: https://erenmuammer.github.io/scrape-report-demo/report/email.html
- The demo shops: [Kettlewick](https://erenmuammer.github.io/scrape-report-demo/kettlewick/),
  [Panfield](https://erenmuammer.github.io/scrape-report-demo/panfield/)
- Run history: the [Actions tab](https://github.com/erenmuammer/scrape-report-demo/actions/workflows/watch.yml)

## What it does

| | |
|---|---|
| **Kettlewick** | Plain HTML with numbered pages. Read with plain HTTP requests. |
| **Panfield** | Draws its catalog with JavaScript, so a plain request sees an empty page. Read with Playwright (headless Chromium), pressing Next until the last page. |
| **Copperlane** | A small server that allows about one request per second, answers faster requests with HTTP 429, fails at random with 503, and every fourth round breaks page 3 with a 500 for the whole run. It runs next to the collector. |

The collector:

- waits between requests to the same site, honours `robots.txt` (including `Crawl-delay`) and `Retry-After`, and retries timeouts, 429 and 5xx with backoff, four attempts in all;
- checks every page it reads. If a selector stops matching, the report says which one, on how many cards and pages. A missing price never counts as a price change, and when any page of a shop failed, items missing from that shop are not reported as removed;
- stores everything in SQLite: runs, checks per shop, problems, listings, one observation per listing per run, and every change with before and after;
- matches competitor listings to our catalog with rules I can explain to a client (below), and lists what it couldn't place for review;
- writes the report as a web page and as an email (HTML and plain text), and rebuilds the dashboard.

Every so often Kettlewick "redesigns" its product cards for one round, like a shop testing a new layout. The run
reports `price selector '.price' matched nothing in 221 of 221 cards, across 10 pages`, keeps the last known prices,
and the next round reads normally again. On a real site the fix is one selector in `sources.yaml`; the test
`test_updated_selectors_read_the_redesign` shows the new selectors reading the new layout.

## Product matching

Shops name the same product differently: `Halvard Stainless Frying Pan 28 cm (HA-1728)`,
`HALVARD - frying pan, 28cm, stainless`, `Halvard 11" Stainless Skillet`. The rules, in order:

1. **Model code.** If the listing shows a model code that is in our catalog (with or without the hyphen), that's the match.
2. **Brand, type and size.** Same brand (with aliases such as `T&R` for Tamsin & Rowe), same product type (with synonyms such as skillet for frying pan), and the same size once units are converted (cm and inches, litres and quarts). If the name has a finish, it has to agree. Exactly one product must fit.
3. **Close name.** Same brand, size doesn't contradict, name similarity at least 0.88. These are marked "check" in the review list.

Everything else goes to the review list with the reason (brand not in our catalog, no size in the name, two products fit).
A line in `data/match_overrides.csv` settles a listing by hand and always wins.

Each demo listing knows which product it really is, but never shows it. `scripts/check_matching.py` compares the
rules' answers with that hidden truth. Result at shop round 3 (`evidence/matching-check.txt`):

```
shop        listings should match  matched  wrong  missed   rules used
kettlewick       222          206      203      0       3   model 142, brand+type+size 58, close name 3
panfield         212          196      195      0       1   model 165, brand+type+size 29, close name 1
copperlane       190          175      170      0       5   model 102, brand+type+size 68
all              624          577      568      0       9
```

The 9 misses are names with no size or a typo the rules can't safely resolve; they sit in the review list.
Real shop data is messier than mine, so on a client's data I'd expect more listings in review, and I'd tune the
synonyms and aliases with them.

## Running it

You need Python 3.11 or newer.

```bash
make setup     # virtualenv, packages, headless Chromium
make test      # 23 tests: parsing, change detection, matching, retries, storage
make demo      # the whole thing locally: shops, 6 collection rounds, report, email, dashboard
```

`make demo` starts the shops on `http://127.0.0.1:8801` and `:8803`, runs six rounds with changes in between, writes the
email to `out/mail/` (or sends it, see below), and serves the dashboard at `http://127.0.0.1:8801/dashboard/`.

Single commands:

```bash
python -m pricewatch run --daily    # collect, report, dashboard, email if today's hasn't gone out
python -m pricewatch collect        # only collect
python -m pricewatch report --send  # rebuild the report and send it now
python -m pricewatch status -n 10   # last runs, checks and problems in the terminal
python -m shops.state tick          # change the demo shops by one round
```

### Email

Copy `.env.example` to `.env` and set one of:

- `RESEND_API_KEY` and `REPORT_TO` (Resend's free tier, no card), or
- `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `REPORT_TO` (any SMTP server).

With neither, the email is written to `out/mail/` as an `.eml` file. The schedule sends once a day, on the first run
after `SEND_HOUR_UTC` (7 by default). The live demo has no mail service connected, so each daily email is kept as a
run artifact in GitHub Actions and the latest one is published at `/report/email.html`.

### The schedule

`.github/workflows/watch.yml` is scheduled for 17 minutes past every hour and can also be started by hand. GitHub
doesn't guarantee scheduled runs on small repositories, so the Actions tab shows when it actually ran. Each run restores the database from the Actions
cache, collects from the live shops, builds the report and the dashboard, sends the email when due, changes the demo
shops for the next round and publishes everything to GitHub Pages. On a client's server the same thing is one cron
line:

```
17 * * * * cd /opt/pricewatch && .venv/bin/python -m pricewatch run --daily >> logs/run.log 2>&1
```

## The practice source

`sources.yaml` also has `books`, which reads two pages of [Books to Scrape](https://books.toscrape.com), a sandbox
made for scraping practice (`toscrape.com` describes it as a fictional bookstore that wants to be scraped). It had no
`robots.txt` when I checked. It's off by default; `SOURCES_EXTRA_BOOKS=1` turns it on. It shows the same collector
reading a site I didn't build. Its prices are in GBP and it isn't matched to the catalog.

## What's in the repo

- `pricewatch/`: the collector. `fetch.py` (polite HTTP), `parse.py` (selectors and checks), `sources.py` (HTTP and browser walkers), `changes.py` (change rules), `matching.py` (matching rules), `collector.py` (one run), `report.py`, `dashboard.py`, `mailer.py`, `templates/`.
- `sources.yaml`: what to watch and the selectors for each shop.
- `shops/`: the made-up catalog, the shops' state and the script that changes it, the static shop builder, the Copperlane server.
- `data/our_catalog.csv`: Fernhill's own products and prices. `data/match_overrides.csv`: manual matches.
- `tests/`: the tests.
- `evidence/`: logs of the runs on GitHub Actions, the matching check, test output.
- `marketing/`: the demo video, gallery images and cover.

## Data I collect for clients

Only data the client is allowed to collect: public pages, at a pace that doesn't strain the site, respecting
`robots.txt` and the site's terms. No logins I haven't been given, no personal data, no getting around blocks.
