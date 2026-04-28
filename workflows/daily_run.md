# Workflow: Daily Run

## Goal
Surface the top ~10 new job postings (last 24h) that match the candidate profile, with a fit score, written to the tracker.

## Inputs
- `profile.json` — candidate profile (titles, skills, domains, seniority).
- `config.py` — `TOP_N`, `MIN_SCORE`, `BLOCKED_COMPANIES`, model IDs.
- `.env` — `ANTHROPIC_API_KEY`.

## Steps
1. **Load** profile from `profile.json`. Init the SQLite tracker.
2. **Search** — call `tools/search.py` with the queries in `workflows/search_roles.md`. Returns raw job dicts.
3. **Dedup** — call `tools/dedup.py` to collapse same-role duplicates (URL, title+company+location).
4. **Score** — call `tools/scorer.py` with the rubric in `workflows/score_role.md`. Strict scoring; no inflation.
5. **Filter & rank** — keep `fit_score >= MIN_SCORE`. Sort by recency, then score. Take top `TOP_N`.
6. **Stamp** — set `date_found = today` (UTC). Assign `id` and `dedup_key`.
7. **Write tracker** — call `tools/db.py` (upsert) and `tools/excel.py` (append-only) per `workflows/update_tracker.md`.

## Output
- New rows in `data/tracker.db` and `data/job_tracker.xlsx` with status `needs_review` / `New`.
- Console summary of top matches.

## Failure handling
- Rate limit → exponential backoff (handled in `tools/scorer.py`); skip job after 4 retries.
- Missing profile or API key → fail loudly, exit non-zero.
- Empty search results → log and exit cleanly. Do not retry without prompting (paid call).
- For any other error: read it, fix, test, write down what changed in `.tmp/agent.log`, update this workflow if the lesson is durable.

## Human-in-the-loop
The agent never auto-applies, never sends outbound contact. Review queue lives in DB rows where `status='needs_review'` — surface via `python review.py`.
