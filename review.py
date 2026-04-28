#!/usr/bin/env python3
"""
Walk the DB review queue (status='needs_review') and tag rows interactively.

Note: this updates the SQLite tracker only. The Excel file's Status column is
owned by the user — sync it manually if you keep both surfaces.
"""

import json
import sys
from textwrap import shorten

from dotenv import load_dotenv

load_dotenv()

from tools.db import get_needs_review, update_status


_ACTIONS = {
    "k": ("keep_reviewing", "Reviewing"),
    "a": ("applied",        "Applied"),
    "s": ("saved",          "Saved"),
    "p": ("pass",           "Pass"),
}


def _print_job(job: dict, idx: int, total: int):
    bd = job.get("score_breakdown") or "{}"
    if isinstance(bd, str):
        try:
            bd = json.loads(bd)
        except Exception:
            bd = {}

    print(f"\n{'─' * 70}")
    print(f"  [{idx}/{total}]  {job['role']}")
    print(f"          {job['company']} — {job.get('location', '') or 'n/a'}")
    print(f"          Posted: {(job.get('posted_date') or '')[:10]}    "
          f"Found: {(job.get('first_seen') or '')[:10]}")
    print(f"          Score:  {job.get('fit_score')}")
    print(f"          Apply:  {job.get('apply_link', '')}")

    if bd:
        print()
        for dim in ("title_match", "responsibility_match", "skill_match",
                    "seniority_match", "domain_match"):
            d = bd.get(dim, {}) if isinstance(bd, dict) else {}
            score = d.get("score", "?")
            reason = shorten(d.get("reason", ""), 60)
            print(f"            {dim:22s} {score:>3}   {reason}")


def main():
    queue = get_needs_review()
    if not queue:
        print("Review queue is empty. Nothing to action.")
        return

    print(f"\n{len(queue)} role(s) waiting for review.")
    print("Actions:  [k]eep reviewing   [a]pplied   [s]aved   [p]ass   [n]ext   [q]uit\n")

    for i, job in enumerate(queue, 1):
        _print_job(job, i, len(queue))
        while True:
            choice = input("\n  Action [k/a/s/p/n/q] > ").strip().lower()
            if choice == "q":
                print("Stopped. Remaining roles untouched.")
                return
            if choice in ("", "n"):
                break
            if choice in _ACTIONS:
                _, db_status = _ACTIONS[choice]
                update_status(job["id"], db_status.lower())
                print(f"  → marked {db_status}")
                break
            print("  ?  use k / a / s / p / n / q")

    print(f"\nDone. Reviewed {len(queue)} role(s).")


if __name__ == "__main__":
    main()
