# Scheduled runs (GitHub Actions)

Pulled from the workflow logs with `scripts/fetch_run_logs.py`. Times are UTC.
`schedule` runs were started by the hourly cron; `workflow_dispatch` ones by hand
(the first deploy, the reset that started the history, and runs started while the hourly
trigger was not yet firing). Two failed runs lost only the Pages publish step; that step
now runs as its own job.

| Started | Trigger | Result | Run |
|---|---|---|---|
| 2026-12-09 17:55 | workflow_dispatch | success | [48367497742](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48367497742) |
| 2026-12-09 17:59 | workflow_dispatch | success | [48368414727](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48368414727) |
| 2026-12-09 18:01 | workflow_dispatch | success | [48368776329](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48368776329) |
| 2026-12-09 19:39 | workflow_dispatch | failure | [48388542900](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48388542900) |
| 2026-12-09 19:41 | workflow_dispatch | success | [48388895808](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48388895808) |
| 2026-12-09 19:43 | workflow_dispatch | success | [48389307489](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48389307489) |
| 2026-12-09 19:53 | workflow_dispatch | failure | [48391215910](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48391215910) |
| 2026-12-09 19:55 | workflow_dispatch | success | [48391586802](https://github.com/erenmuammer/scrape-report-demo/actions/runs/48391586802) |

## 2026-12-09 17:55 UTC, workflow_dispatch

```
The shops are not live yet; this run only publishes them.
```

## 2026-12-09 17:59 UTC, workflow_dispatch

```
  source=kettlewick  status=ok  items=219  baseline=True
  source=panfield  status=ok  items=209  baseline=True
  source=copperlane  status=ok  items=193  baseline=True
run 1 finished: ok (shop round 1)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: written to /home/runner/work/scrape-report-demo/scrape-report-demo/out/mail/report-20261209-1800.eml (no mail settings in .env)
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   1  2026-12-09T18:00:30+00:00  workflow_dispatch ok       shop round 1
         kettlewick  http    ok        219 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        209 items  7 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    ok        193 items  5 pages ok, 0 failed, 5 requests, 0 retries
```

## 2026-12-09 18:01 UTC, workflow_dispatch

```
Reset: publishing fresh shops, nothing collected.
```

## 2026-12-09 19:39 UTC, workflow_dispatch

```
  source=kettlewick  status=ok  items=222  baseline=True
  source=panfield  status=ok  items=212  baseline=True
  source=copperlane  status=ok  items=190  baseline=True
run 1 finished: ok (shop round 0)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: written to /home/runner/work/scrape-report-demo/scrape-report-demo/out/mail/report-20261209-1940.eml (no mail settings in .env)
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   1  2026-12-09T19:40:32+00:00  workflow_dispatch ok       shop round 0
         kettlewick  http    ok        222 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        212 items  8 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    ok        190 items  5 pages ok, 0 failed, 6 requests, 1 retries
```

## 2026-12-09 19:41 UTC, workflow_dispatch

```
  source=kettlewick  status=ok  items=222  baseline=False
  source=panfield  status=ok  items=212  baseline=False
  source=copperlane  status=ok  items=190  baseline=False  price_down=2  sold_out=2  back_in_stock=1
run 2 finished: ok (shop round 0)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: today's report already went out, skipping
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   2  2026-12-09T19:42:27+00:00  workflow_dispatch ok       shop round 0
         kettlewick  http    ok        222 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        212 items  8 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    ok        190 items  5 pages ok, 0 failed, 5 requests, 0 retries
```

## 2026-12-09 19:43 UTC, workflow_dispatch

```
  source=kettlewick  status=ok  items=222  baseline=False  price_down=4  sold_out=5  back_in_stock=5  price_up=1  new=1  removed=1
  source=panfield  status=ok  items=211  baseline=False  back_in_stock=6  price_up=3  price_down=13  sold_out=2  removed=1
  source=copperlane  status=partial  items=80  baseline=False  sold_out=1  price_down=4  price_up=1
run 3 finished: partial (shop round 2)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: today's report already went out, skipping
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   3  2026-12-09T19:51:34+00:00  workflow_dispatch partial  shop round 2
         kettlewick  http    ok        222 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        211 items  8 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    partial    80 items  2 pages ok, 1 failed, 6 requests, 3 retries
         ! copperlane: HTTP 500 after 4 attempts
         ! copperlane: some pages or fields could not be read, so this shop's missing items were not reported as removed and unreadable prices kept their last known value
```

## 2026-12-09 19:53 UTC, workflow_dispatch

```
  source=kettlewick  status=partial  items=222  baseline=False
  source=panfield  status=ok  items=212  baseline=False  price_down=2  back_in_stock=6  price_up=2  sold_out=1  new=1
  source=copperlane  status=ok  items=190  baseline=False  price_down=7  back_in_stock=4  sold_out=1  new=1  removed=1
run 4 finished: partial (shop round 3)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: today's report already went out, skipping
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   4  2026-12-09T19:54:22+00:00  workflow_dispatch partial  shop round 3
         kettlewick  http    partial   222 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        212 items  8 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    ok        190 items  5 pages ok, 0 failed, 5 requests, 0 retries
         ! kettlewick: price selector '.price' matched nothing in 222 of 222 cards, across 10 pages
         ! kettlewick: stock selector '.stock' matched nothing in 222 of 222 cards, across 10 pages
         ! kettlewick: some pages or fields could not be read, so this shop's missing items were not reported as removed and unreadable prices kept their last known value
```

## 2026-12-09 19:55 UTC, workflow_dispatch

```
  source=kettlewick  status=partial  items=222  baseline=False
  source=panfield  status=ok  items=212  baseline=False
  source=copperlane  status=ok  items=191  baseline=False  price_up=2  sold_out=3  back_in_stock=2  new=1
run 5 finished: partial (shop round 3)
report: /home/runner/work/scrape-report-demo/scrape-report-demo/site/report/index.html
email: today's report already went out, skipping
dashboard: /home/runner/work/scrape-report-demo/scrape-report-demo/site/dashboard/index.html
run   5  2026-12-09T19:55:58+00:00  workflow_dispatch partial  shop round 3
         kettlewick  http    partial   222 items  10 pages ok, 0 failed, 10 requests, 0 retries
         panfield    browser ok        212 items  8 pages ok, 0 failed, 1 requests, 0 retries
         copperlane  http    ok        191 items  5 pages ok, 0 failed, 5 requests, 0 retries
         ! kettlewick: price selector '.price' matched nothing in 198 of 198 cards, across 9 pages
         ! kettlewick: stock selector '.stock' matched nothing in 198 of 198 cards, across 9 pages
         ! kettlewick: some pages or fields could not be read, so this shop's missing items were not reported as removed and unreadable prices kept their last known value
```
