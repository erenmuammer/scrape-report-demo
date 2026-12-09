#!/bin/sh
# Puts the local copy of the shops at the round where Kettlewick changes its layout,
# with three collection rounds of history behind it. Used before recording.
cd "$(dirname "$0")/../.." || exit 1
.venv/bin/python scripts/local_demo.py --rounds 3 --no-serve > /dev/null
.venv/bin/python -m shops.state tick > /dev/null
.venv/bin/python -m shops.build
