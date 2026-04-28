# Workflow: Update Tracker

## Goal
Persist new roles to the SQLite store and the Excel sheet **append-only**. Never overwrite human edits to status, notes, or `date_applied`.

## Inputs
- List of scored job dicts (post-filter, top N).
- `dedup_key` and `date_found` already stamped by the agent.

## Tools
- `tools/db.py` — SQLite upsert.
- `tools/excel.py` — Excel append (skips rows whose `dedup_key` is already present).

## Append-only contract
1. **Match by `dedup_key`** — `md5(company|role|location|apply_link)` (normalized).
2. **Existing row in DB** → only merge `source_urls` and bump `updated_at`. Preserve `status`, `notes`, `date_applied`, `contact_status`, `first_seen`.
3. **Existing row in Excel** → skip entirely. The user-facing sheet is the source of truth for human edits.
4. **New row** → insert with `status='needs_review'` (DB) and `Status='New'` (Excel). Stamp `first_seen` (DB, full ISO) and `Date Found` (Excel, `YYYY-MM-DD`).

## Excel layout
Columns A–Q. `Date Found` at column F. Header schema is migration-checked; old layouts archive to `data/job_tracker_legacy.xlsx`.

| Col | Field | Notes |
|---|---|---|
| A | Role | wraps |
| B | Company | |
| C | Req ID | monospace |
| D | Location | |
| E | Posted | from posting |
| F | Date Found | when the agent saw it |
| G | Source | google / linkedin |
| H | Fit Score | colored ≥7.5 |
| I–M | Dimension scores | title / resp / skills / seniority / domain |
| N | Status | dropdown: New / Reviewing / Applied / Saved / Interview / Offer / Rejected / Pass |
| O | Notes | user-edited |
| P | Apply → | hyperlink |
| Q | dedup_key | hidden |

## Status lifecycle
`New` → `Reviewing` → (`Applied` | `Saved` | `Pass`) → `Interview` → (`Offer` | `Rejected`).

The agent never changes status after creation. The user drives state via the dropdown in Excel or via `python review.py`.

## Failure handling
- DB locked: retry once, then fail loudly.
- Excel file open in another process: print a clear error and skip the Excel write (DB is still authoritative).
- Schema mismatch: archive old file to `data/job_tracker_legacy.xlsx` and recreate.
