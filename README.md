# CareerFit — Agentic Career Workflow Assistant

CareerFit is a personal job-discovery agent. Every morning it surfaces a short list of roles worth your attention — scored against your profile and dropped straight into a tracker you actually use.

You stay in the driver's seat. The agent does the searching, reading, and ranking. You decide who to talk to.

---

## The Problem

Job hunting at the senior PM level is not a volume problem — it's a **signal-to-noise problem**.

- LinkedIn buries fresh postings under reposts and ghost listings.
- "AI Product Manager" returns thousands of hits, most of which aren't real fits.
- Spreadsheets get stale within a week.

CareerFit collapses the daily 90-minute scroll into a 5-minute review of **10 ranked roles** with the context already attached.

---

## How the Agentic Workflow Works

The system is built on the **WAT framework — Workflows, Agent, Tools**:

| Layer | What it is | Where it lives |
|---|---|---|
| **Workflows** | Plain-English SOPs the agent reads to decide what to do next | `workflows/*.md` |
| **Agent** | The reasoning layer (Claude) that follows the workflow, picks tools, handles errors | `agent.py` |
| **Tools** | Deterministic Python scripts for search, dedup, scoring, DB/Excel writes | `tools/*.py` |

The split keeps reasoning and execution separate: the agent thinks, the tools work. That makes the system easier to debug, easier to extend, and harder to break.

---

## Key Features

- **Role discovery** — daily search across Greenhouse, Lever, and Ashby for senior/staff/principal AI PM roles.
- **Fit scoring (0–10)** — weighted rubric covering title match, responsibilities, skills, seniority, and domain fit. Strict scoring, no inflation.
- **Smart filtering** — company blocklist, minimum score threshold, and recency-weighted ranking.
- **Append-only tracker** — writes to both SQLite (`tracker.db`) and Excel (`job_tracker.xlsx`); your status notes and applied dates are never overwritten.
- **Human-in-the-loop review** — `python review.py` walks you through `needs_review` rows so you choose what to pursue.
- **Recommendation-only by design** — agent never auto-applies, never sends outreach, never contacts a hiring manager.

---

## How It Works (Step-by-Step)

1. **Load** your profile from `profile.json` (titles, skills, domains, seniority).
2. **Search** Greenhouse / Lever / Ashby for postings matching your target titles.
3. **Dedup** — collapse cross-board duplicates by URL and `title+company+location`.
4. **Score** each role against the rubric in [workflows/score_role.md](workflows/score_role.md).
5. **Rank & filter** — keep `fit_score >= 7.0`, sort by recency then score, take top 10.
6. **Write** new rows to `data/tracker.db` and `data/job_tracker.xlsx` with status `needs_review`.
7. **Review** — you open the tracker (or run `review.py`) and decide who's worth contacting.

---

## The Morning Workflow

```bash
# One-shot: run once, see top 10, exit
python run.py --now

# Daily mode: run every morning at 07:00 local
python run.py
```

After the run finishes:

1. Open `data/job_tracker.xlsx` (or run `python review.py` for a CLI walkthrough).
2. Skim the top 10. Each row already has fit score and apply link.
3. Mark rows you want to pursue (`Status` column) and add `Notes` / `date_applied` as you act.
4. Next morning's run **appends** new roles. Your edits are preserved.

---

## What CareerFit Does NOT Do

These are out of scope by design:

- **No auto-apply.** The agent never submits an application.
- **No resume generation or rewriting.** Bring your own resume.
- **No cover letters.** Out of scope.
- **No outbound contact.** The agent will never email a recruiter or message a hiring manager on your behalf.

The output is a curated shortlist. Every action that touches another human is yours.

---

## Setup

**Requirements:** Python 3.10+, an Anthropic API key.

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Add your API key
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env

# 3. Edit your profile
#    Update profile.json with your titles, skills, domains, seniority.

# 4. (Optional) Tune config.py
#    TOP_N, MIN_SCORE, BLOCKED_COMPANIES, SEARCH_QUERIES

# 5. Run it
python run.py --now
```

First run creates `data/tracker.db` and `data/job_tracker.xlsx` automatically.

---

## Example Output

**Console summary** at the end of a run:

```
============================================================
  CareerFit Agent — 2026-04-27 07:03
============================================================

[1/4] Running searches...
[2/4] Deduplicating 47 results...
  → 31 unique postings
[3/4] Scoring 31 jobs...
[4/4] Filtering and ranking...
  → 12 qualified (score > 7.0), showing top 10

  Top 10 results saved to tracker.db + job_tracker.xlsx
============================================================
```

**Excel tracker** (`data/job_tracker.xlsx`):

| Date Found | Company | Role | Location | Fit Score | Status | Apply Link |
|---|---|---|---|---|---|---|
| 2026-04-27 | Anthropic | AI Product Manager, Platform | SF / Remote | 9.2 | needs_review | greenhouse.io/... |
| 2026-04-27 | Databricks | Senior PM, Agentic AI | Mountain View | 8.7 | needs_review | greenhouse.io/... |
| 2026-04-27 | Adobe | Principal PM, Generative AI | San Jose | 8.4 | needs_review | greenhouse.io/... |
| 2026-04-27 | Snowflake | Staff PM, AI Platform | Remote | 8.1 | needs_review | greenhouse.io/... |
| 2026-04-27 | Salesforce | Senior PM, Einstein AI | SF | 7.8 | needs_review | greenhouse.io/... |

Status, Notes, and date_applied columns are user-owned — the agent never overwrites them.

---

## Project Structure

```
CareerFit/
├── agent.py              # Pipeline coordinator
├── run.py                # CLI entry (--now or scheduled)
├── review.py             # Interactive review of needs_review rows
├── config.py             # TOP_N, MIN_SCORE, blocklist, search queries
├── profile.json          # Candidate profile
├── workflows/            # SOPs the agent reads
├── tools/                # Search, dedup, scorer, db, excel
├── data/                 # tracker.db + job_tracker.xlsx
└── docs/design.md        # Long-form rationale
```

---

## Why This Design

Two principles drive everything:

1. **Humans decide; agents prepare.** Application and outreach decisions are too consequential for an LLM. The agent's job is to make those decisions cheap to make well.
2. **Workflows in Markdown, work in Python.** Reasoning lives in plain English the user can read and edit. Execution lives in deterministic scripts. When something breaks, you can tell which layer broke.
