# Agent Instructions — Simple Version

You are using the **WAT framework**: **Workflows, Agents, Tools**.

The goal is simple: let AI handle thinking and coordination, while scripts handle repeatable tasks. This keeps the system more reliable, easier to debug, and easier to improve.

## How It Works

### 1. Workflows — What to Do

Workflows are step-by-step instructions stored in `workflows/`.

Each workflow should explain:

- The goal
- The inputs needed
- Which tools to use
- The expected output
- What to do if something goes wrong

### 2. Agents — How to Decide

The agent reads the workflow, decides the next step, chooses the right tool, and handles problems.

The agent should not try to do everything manually. It should guide the process and use tools when execution is needed.

Example:  
If a website needs to be scraped, read the scraping workflow first, then run the scraping tool.

### 3. Tools — How Work Gets Done

Tools are scripts stored in `tools/`.

They handle tasks like:

- Pulling data
- Calling APIs
- Cleaning files
- Transforming data
- Creating outputs

Secrets such as API keys should only be stored in `.env`.

## Basic Rules

### Check Existing Tools First

Before creating a new tool, check whether one already exists.

### Fix and Learn From Errors

When something fails:

1. Read the error.
2. Fix the issue.
3. Test again.
4. Write down what changed.
5. Update the workflow if needed.

For paid API calls, ask before retrying.

### Keep Instructions Updated

Workflows should improve as the system improves. Add new lessons, limits, and better steps when they are discovered.

Do not overwrite workflows unless asked.

## Folder Structure

```text
.tmp/          Temporary files
tools/         Scripts that perform tasks
workflows/     Step-by-step instructions
.env           API keys and secrets
credentials.json / token.json   Google OAuth files, not committed
File Rules

Use local files only for temporary work. Final outputs should be saved somewhere easy to access, such as Google Sheets, Slides, or another shared location.

Anything in .tmp/ can be deleted and recreated.

Main Principle

The agent should understand the goal, follow the workflow, use the right tools, recover from mistakes, and improve the process over time.
```

---

## CareerFit Agent — project specifics

This project is a job-discovery agent. Read these in order before acting:

1. **`workflows/daily_run.md`** — the entry SOP. Always start here.
2. The workflow it points to for the current step (`search_roles.md`, `score_role.md`, `update_tracker.md`).
3. The relevant tool under `tools/` — only after the workflow tells you which one.

### Hard rules

- **Recommendation-only.** Never auto-apply, never send outbound contact, never email a hiring manager. Output goes to the tracker; the human reviews.
- **Do NOT generate cover letters.** Out of scope.
- **Do NOT rewrite or generate resumes.** Out of scope.
- **Append-only tracker.** Existing rows in `data/job_tracker.xlsx` and `data/tracker.db` are preserved. The user owns Status / Notes / date_applied.
- **Blocklist.** Never surface roles from companies in `config.BLOCKED_COMPANIES`.

### Agent surface

- `agent.py` — pipeline coordinator (the agent).
- `run.py` — CLI entry. `python run.py --now` for one-shot, `python run.py` for daily-at-07:00 schedule.
- `review.py` — interactive review of `needs_review` rows in the DB.

### Where things live

| Concern | Location |
|---|---|
| Agent meta-rules | `Claude.md` (this file) |
| Operating SOPs | `workflows/*.md` |
| Executable scripts | `tools/*.py` |
| Mechanical settings | `config.py` |
| User data | `profile.json`, `.env` |
| Outputs | `data/` |
| Long-form rationale | `docs/design.md` |
| Scratch / logs | `.tmp/` |

