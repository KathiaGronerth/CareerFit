import json
import uuid
from datetime import datetime, timezone

import anthropic

from config import PROFILE_PATH, MIN_SCORE, TOP_N
from tools.db import init_db, upsert_job
from tools.dedup import dedup_jobs, make_dedup_key
from tools.excel import update_excel
from tools.search import run_search
from tools.scorer import score_jobs


def load_profile() -> dict:
    with open(PROFILE_PATH, "r") as f:
        return json.load(f)


def run():
    print(f"\n{'='*60}")
    print(f"  CareerFit Agent — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"{'='*60}\n")

    init_db()
    profile = load_profile()
    client = anthropic.Anthropic()

    # 1. Search
    print("[1/4] Running searches...")
    jobs = run_search(client)
    if not jobs:
        print("  No jobs found. Exiting.")
        return []

    # 2. Dedup
    print(f"\n[2/4] Deduplicating {len(jobs)} results...")
    jobs = dedup_jobs(jobs)
    print(f"  → {len(jobs)} unique postings")

    # 3. Score all jobs
    print(f"\n[3/4] Scoring {len(jobs)} jobs...")
    jobs = score_jobs(client, jobs, profile)

    # 4. Filter, sort, take top N
    print(f"\n[4/4] Filtering and ranking...")

    def keep(job):
        return job["fit_score"] >= MIN_SCORE

    qualified = [j for j in jobs if keep(j)]
    qualified.sort(key=lambda j: (-_posted_sort_key(j), -j["fit_score"]))
    top = qualified[:TOP_N]
    print(f"  → {len(qualified)} qualified (score > {MIN_SCORE}), showing top {len(top)}")

    # Assign IDs and dedup keys, upsert to tracker
    today = datetime.now(timezone.utc).date().isoformat()
    for job in top:
        job["id"] = str(uuid.uuid4())
        job["dedup_key"] = make_dedup_key(
            job["company"], job["role"], job.get("location", ""), job.get("apply_link", "")
        )
        job["date_found"] = today
        upsert_job(job)

    update_excel(top)

    print(f"\n{'='*60}")
    print(f"  Top {len(top)} results saved to tracker.db + job_tracker.xlsx")
    print(f"{'='*60}\n")
    return top


def _posted_sort_key(job: dict) -> int:
    raw = job.get("posted_date", "")
    # Try ISO date first
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            dt = datetime.strptime(raw[:len(fmt)], fmt)
            return int(dt.timestamp())
        except (ValueError, TypeError):
            pass
    # Relative like "2 hours ago", "1 day ago" → rough negative offset
    if "hour" in raw:
        nums = [int(s) for s in raw.split() if s.isdigit()]
        hours = nums[0] if nums else 24
        return int(datetime.now(timezone.utc).timestamp()) - hours * 3600
    if "day" in raw:
        nums = [int(s) for s in raw.split() if s.isdigit()]
        days = nums[0] if nums else 2
        return int(datetime.now(timezone.utc).timestamp()) - days * 86400
    return 0
