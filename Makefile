PY ?= .venv/bin/python

.PHONY: setup demo test run status clean

setup:            ## create the virtualenv, install packages and the browser
	python3 -m venv .venv
	$(PY) -m pip install -q -r requirements.txt
	$(PY) -m playwright install chromium-headless-shell

demo:             ## everything, locally: shops, 6 collection rounds, report, email, dashboard
	$(PY) scripts/local_demo.py

test:
	$(PY) -m pytest -q

run:              ## one real run against the sources in .env (what the schedule calls)
	$(PY) -m pricewatch run --daily

status:
	$(PY) -m pricewatch status -n 10

clean:
	rm -rf data/pricewatch.db out site/report site/dashboard
