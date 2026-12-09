"""SQLite history: every run, every source check, every observation and every change."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  trigger TEXT,                -- schedule, manual, demo
  status TEXT,                 -- ok, partial, failed
  shop_round INTEGER           -- round of the demo shops, read from the pages when available
);
CREATE TABLE IF NOT EXISTS checks (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id),
  source TEXT NOT NULL,
  method TEXT,                 -- http or browser
  status TEXT NOT NULL,        -- ok, partial, failed
  pages_ok INTEGER, pages_failed INTEGER,
  items INTEGER, requests INTEGER, retries INTEGER,
  duration_s REAL
);
CREATE TABLE IF NOT EXISTS issues (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id),
  source TEXT NOT NULL,
  kind TEXT NOT NULL,          -- selector, http, robots, parse
  detail TEXT NOT NULL,
  url TEXT
);
CREATE TABLE IF NOT EXISTS listings (
  id INTEGER PRIMARY KEY,
  source TEXT NOT NULL,
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  model TEXT,
  url TEXT,
  currency TEXT DEFAULT 'USD',
  first_run INTEGER, last_run INTEGER,
  active INTEGER NOT NULL DEFAULT 1,
  product_sku TEXT,            -- our SKU when matched
  match_rule TEXT,
  match_score REAL,
  UNIQUE(source, key)
);
CREATE TABLE IF NOT EXISTS observations (
  run_id INTEGER NOT NULL REFERENCES runs(id),
  listing_id INTEGER NOT NULL REFERENCES listings(id),
  price_cents INTEGER,
  in_stock INTEGER,
  stock_qty INTEGER,
  PRIMARY KEY (run_id, listing_id)
);
CREATE TABLE IF NOT EXISTS changes (
  id INTEGER PRIMARY KEY,
  run_id INTEGER NOT NULL REFERENCES runs(id),
  listing_id INTEGER NOT NULL REFERENCES listings(id),
  kind TEXT NOT NULL,          -- price_up, price_down, sold_out, back_in_stock, new, removed
  before_value TEXT,
  after_value TEXT
);
CREATE TABLE IF NOT EXISTS products (
  sku TEXT PRIMARY KEY, model TEXT, brand TEXT, product TEXT, finish TEXT,
  size REAL, unit TEXT, category TEXT, our_price_cents INTEGER
);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY,
  run_id INTEGER REFERENCES runs(id),
  created_at TEXT, kind TEXT, sent_to TEXT, delivery TEXT
);
CREATE INDEX IF NOT EXISTS obs_listing ON observations(listing_id);
CREATE INDEX IF NOT EXISTS changes_run ON changes(run_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def connect(path: str | Path) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    return con


def load_products(con: sqlite3.Connection, csv_path: str | Path) -> int:
    import csv
    with open(csv_path, newline="") as f:
        rows = list(csv.DictReader(f))
    con.executemany(
        "INSERT OR REPLACE INTO products VALUES (?,?,?,?,?,?,?,?,?)",
        [(r["our_sku"], r["model"], r["brand"], r["product"], r["finish"], float(r["size"]), r["unit"],
          r["category"], round(float(r["our_price"]) * 100)) for r in rows])
    con.commit()
    return len(rows)
