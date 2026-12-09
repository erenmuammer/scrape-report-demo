"""Pulls the logs of the scheduled GitHub Actions runs into evidence/scheduled-runs.md.
Needs the GitHub CLI (gh), signed in.

    python scripts/fetch_run_logs.py
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence" / "scheduled-runs.md"
KEEP = re.compile(r"(source=|run \d+ (started|finished)|^run\s+\d+\s|^\s+(kettlewick|panfield|copperlane)\s|^\s+! |email:|report:|dashboard:|not live|Reset:)")


def gh(*args: str) -> str:
    return subprocess.run(["gh", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def main() -> None:
    runs = json.loads(gh("run", "list", "-w", "watch.yml", "-L", "100", "--json",
                         "databaseId,event,status,conclusion,createdAt,updatedAt,url"))
    runs = [r for r in runs if r["status"] == "completed"]
    runs.sort(key=lambda r: r["createdAt"])
    lines = ["# Scheduled runs (GitHub Actions)", "",
             "Pulled from the workflow logs with `scripts/fetch_run_logs.py`. Times are UTC.",
             "`schedule` runs were started by the hourly cron; `workflow_dispatch` ones by hand",
             "(the first deploy, the reset that started the history, and runs started while the hourly", "trigger was not yet firing). Two failed runs lost only the Pages publish step; that step", "now runs as its own job.", "",
             "| Started | Trigger | Result | Run |", "|---|---|---|---|"]
    for r in runs:
        lines.append(f"| {r['createdAt'].replace('T', ' ')[:16]} | {r['event']} | {r['conclusion']} | [{r['databaseId']}]({r['url']}) |")
    lines.append("")
    for r in runs:
        log = gh("run", "view", str(r["databaseId"]), "--log")
        picked = []
        for raw in log.splitlines():
            parts = raw.split("\t", 2)
            if len(parts) < 3 or parts[1] != "Collect, report, email":
                continue
            text = re.sub(r"^﻿?\S+Z ", "", parts[2])
            if text.startswith(("##[", "\x1b[36;1m")) or "python -m pricewatch" in text:
                continue
            if KEEP.search(text):
                picked.append(text.rstrip())
        lines += [f"## {r['createdAt'].replace('T', ' ')[:16]} UTC, {r['event']}", "", "```", *(picked or ["(no output)"]), "```", ""]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(lines))
    sched = sum(1 for r in runs if r["event"] == "schedule")
    print(f"{len(runs)} runs ({sched} scheduled) written to {OUT}")


if __name__ == "__main__":
    main()
