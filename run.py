#!/usr/bin/env python3
"""
Entry point for the CareerFit Agent.

Usage:
  python run.py          — schedule daily run at 07:00
  python run.py --now    — run immediately once and exit
"""

import sys
import json
from dotenv import load_dotenv

load_dotenv()

from tabulate import tabulate
from agent import run


def print_table(jobs: list[dict]):
    if not jobs:
        print("No qualifying jobs found today.")
        return

    headers = ["#", "Role", "Company", "Posted", "Score", "Apply Link"]
    rows = []
    for i, job in enumerate(jobs, 1):
        rows.append([
            i,
            _truncate(job.get("role", ""), 45),
            _truncate(job.get("company", ""), 22),
            job.get("posted_date", "")[:10],
            job.get("fit_score", 0),
            _truncate(job.get("apply_link", ""), 55),
        ])

    print(tabulate(rows, headers=headers, tablefmt="rounded_outline"))
    print()


def print_detail(jobs: list[dict]):
    for i, job in enumerate(jobs, 1):
        print(f"\n{'─'*60}")
        print(f"  #{i}  {job['role']}")
        print(f"       {job['company']} — {job.get('location', '')}")
        print(f"       Posted: {job.get('posted_date', '')}  |  Score: {job.get('fit_score')}")
        print(f"       Apply: {job.get('apply_link', '')}")

        breakdown = job.get("score_breakdown", {})
        if isinstance(breakdown, str):
            try:
                breakdown = json.loads(breakdown)
            except Exception:
                breakdown = {}

        if breakdown:
            print(f"\n       Score breakdown:")
            dims = ["title_match", "responsibility_match", "skill_match",
                    "seniority_match", "domain_match"]
            for dim in dims:
                d = breakdown.get(dim, {})
                score = d.get("score", "?")
                reason = d.get("reason", "")
                print(f"         {dim:25s} {score:>3}  {reason}")


def _truncate(s: str, n: int) -> str:
    return s if len(s) <= n else s[:n - 1] + "…"


def main():
    if "--now" in sys.argv or "-n" in sys.argv:
        jobs = run()
        print_table(jobs)
        print_detail(jobs)
        return

    # Scheduled daily mode
    import schedule
    import time

    def scheduled_run():
        jobs = run()
        print_table(jobs)
        print_detail(jobs)

    print("Scheduler started. Agent will run daily at 07:00.")
    print("Press Ctrl+C to stop. Run with --now to trigger immediately.\n")

    schedule.every().day.at("07:00").do(scheduled_run)

    while True:
        schedule.run_pending()
        time.sleep(30)


if __name__ == "__main__":
    main()
