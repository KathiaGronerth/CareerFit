# CareerFit Agent — System Design

**Owner:** Kathia Villavicencio
**Profile:** Senior AI Product Manager — Enterprise Platforms, LLM & Agentic Workflows
**Mode:** Recommendation-only (no auto-apply, no outbound contact without explicit approval)
**Scope:** USA, tech companies, last 24 hours, top 10 per run

---

## 1. Executive Summary

A daily agent that ingests your resume, searches Google and LinkedIn for AI/PM roles posted in the last 24 hours at tech companies, scores them against your profile with a strict rubric, deduplicates across sources, identifies likely hiring managers from public data, and writes everything to a persistent tracker. Nothing is ever submitted, sent, or marked as applied without your explicit approval in a daily review queue.

---

## 2. System Architecture

```
                  ┌─────────────────────────┐
                  │  Scheduler (Cron / n8n) │  ← 07:00 local, daily
                  └───────────┬─────────────┘
                              │
                ┌─────────────▼──────────────┐
                │   Orchestrator Agent        │  (Claude Sonnet 4.x, controller LLM)
                │   - Reads resume profile   │
                │   - Plans the run          │
                │   - Calls sub-agents       │
                └──┬────────────┬────────────┘
                   │            │
        ┌──────────▼───┐   ┌────▼──────────────┐
        │  Search Sub   │   │  Enrichment Sub   │
        │  -Agent       │   │  -Agent           │
        │               │   │                   │
        │ • Google      │   │ • Hiring mgr      │
        │   (web_search)│   │   discovery       │
        │ • Apify       │   │ • Company profile │
        │   LinkedIn    │   │                   │
        │   scraper     │   │                   │
        └──────┬────────┘   └────────┬──────────┘
               │                     │
               └──────────┬──────────┘
                          ▼
                 ┌────────────────────┐
                 │  Scoring Sub-Agent │  (strict rubric, LLM-as-judge)
                 └──────────┬─────────┘
                            ▼
                 ┌────────────────────┐
                 │  Dedup + Merge     │  (primary key + fuzzy match)
                 └──────────┬─────────┘
                            ▼
                 ┌────────────────────┐
                 │  Tracker (SQLite   │
                 │  or Airtable /     │
                 │  Google Sheets)    │
                 └──────────┬─────────┘
                            ▼
                 ┌────────────────────┐
                 │  Review Queue UI   │  ← you approve / reject / save
                 └────────────────────┘
```

---

## 3. Agent Components

| Component | Responsibility | Model / Tool |
|---|---|---|
| **Orchestrator** | Plans the run, delegates, enforces approval gate | Claude Sonnet 4.x with tool use |
| **Resume Profile Loader** | Parses your resume once, caches a structured profile (titles, skills, seniority, domains) | Claude + JSON schema |
| **Google Search Sub-Agent** | Queries Google for `site:greenhouse.io`, `site:lever.co`, `site:ashbyhq.com`, company career pages with 24h filter | Claude `web_search` + `web_fetch` |
| **LinkedIn Search Sub-Agent** | Runs Apify LinkedIn Jobs Scraper with date filter = past 24h | Apify actor `bebity/linkedin-jobs-scraper` or `curious_coder/linkedin-jobs-scraper` |
| **Dedup + Merge** | Normalizes records, applies primary key + fuzzy match, reconciles cross-source | Deterministic Python / Node |
| **Scoring Sub-Agent** | Applies the 5-dimension rubric with strict anchors | Claude Sonnet 4.x (LLM-as-judge with rubric) |
| **Hiring Manager Finder** | Searches LinkedIn + company site for the closest relevant leader | Claude `web_search` + LinkedIn public profile lookup via Apify |
| **Tracker Writer** | Upserts rows into the persistent store | SQLite / Airtable / Google Sheets API |
| **Review Queue UI** | Presents shortlist, collects your decision | Simple web dashboard or Airtable view |

---

## 4. Tool Stack

- **LLM:** Claude Sonnet 4.x (orchestrator + scoring). Claude Haiku 4.5 for cheap, high-volume parse tasks.
- **Web discovery:** Claude web_search, web_fetch.
- **LinkedIn scraping:** Apify LinkedIn Jobs Scraper (respect ToS, polite rate limits).
- **Storage:** SQLite for local, or Airtable / Google Sheets for a hosted tracker with a native review UI.
- **Scheduler:** cron, n8n, or GitHub Actions on a schedule.
- **Secrets:** `.env` for Apify token, Airtable key, etc. Never in source control.

---

## 5. Data Model — Tracker Schema

Single table, primary store:

| Column | Type | Notes |
|---|---|---|
| `id` | string (uuid) | Primary key |
| `dedup_key` | string | `sha1(normalized(company) + normalized(role) + normalized(location) + normalized(apply_domain))` |
| `role` | string | Canonical title, cleaned |
| `role_raw` | string | Original title string |
| `company` | string | Canonical company name |
| `location` | string | City, State (or "Remote - US") |
| `posted_date` | datetime | ISO 8601, UTC |
| `first_seen` | datetime | When the agent first observed it |
| `source` | enum | `google`, `linkedin`, `both` |
| `source_urls` | json array | All URLs seen for this role |
| `apply_link` | string | Preferred apply URL (company site > LinkedIn) |
| `fit_score` | float | 0–10, one decimal |
| `score_breakdown` | json | Sub-scores for each rubric dimension |
| `hiring_manager` | string | Name + title, or `Unclear` |
| `hiring_manager_source` | string | URL backing the identification |
| `status` | enum | `new`, `needs_review`, `approved_to_apply`, `rejected`, `saved_for_later`, `applied`, `interviewing`, `closed` |
| `date_applied` | datetime | Null until you approve and apply |
| `contact_status` | enum | `none`, `viewed_profile`, `connection_sent`, `replied`, `intro_meeting` |
| `notes` | text | Free-form |
| `updated_at` | datetime | Last modified |

---

## 6. Search Pipeline

### 6.1 Google path
For each of these query templates the agent runs one search, constrained to the last 24 hours (`tbs=qdr:d`):

- `"AI Product Manager" site:greenhouse.io`
- `"Senior Product Manager" "LLM" OR "RAG" OR "agentic" site:greenhouse.io`
- `"Product Manager" "AI" (site:lever.co OR site:ashbyhq.com OR site:jobs.careers.microsoft.com)`
- `"AI Product Manager" ("Google" OR "Meta" OR "Microsoft" OR "Amazon" OR "Nvidia" OR "Snowflake" OR "Databricks" OR "Anthropic" OR "OpenAI" OR "Adobe" OR "Salesforce")`
- Platform/enterprise variants: `"Senior Product Manager" "platform" OR "enterprise" "AI"` on the same sites.

For each hit, `web_fetch` the posting, extract: title, company, location, posted date, description, apply URL.

### 6.2 LinkedIn path
Apify LinkedIn Jobs Scraper input:
```json
{
  "searchQueries": [
    "AI Product Manager",
    "Senior Product Manager AI",
    "Product Manager LLM",
    "Product Manager Platform",
    "AI Product Lead"
  ],
  "location": "United States",
  "datePosted": "past-24-hours",
  "experienceLevel": ["mid-senior", "director"],
  "remote": ["on-site", "hybrid", "remote"],
  "limit": 200
}
```

### 6.3 Merge
Concatenate both lists into a single in-memory set, then run dedup.

---

## 7. Scoring Formula

Each role is scored 1–10 on five dimensions, then weighted. Scoring is strict — a 10 means near-perfect, a 7 is the floor to keep, anything below 7 is dropped.

| Dimension | Weight | Rubric anchors |
|---|---|---|
| **Title match** | 22% | 10 = "Senior/Staff AI PM" or "Sr PM, AI/ML"; 7 = "Senior PM" with AI in scope; 5 = generic Senior PM; 3 = Associate PM or non-PM; 1 = mismatch |
| **Responsibility match** | 28% | 10 = owns LLM/RAG/agentic workflow products end-to-end; 7 = AI-adjacent PM work + clear enterprise/platform scope; 5 = general PM at AI company; ≤3 = little overlap |
| **Skill match** | 22% | 10 = explicit match on LLM, RAG, agentic, prompt design, model eval, enterprise SaaS, cross-platform; 7 = 4–5 of those; 5 = 2–3; ≤3 = <2 |
| **Seniority match** | 11% | 10 = Senior/Principal/Staff PM or PM Lead; 7 = Senior PM; 5 = PM II; ≤3 = Director+ requiring 15+ yrs or APM |
| **Domain / product match** | 17% | 10 = AI platform, developer platform, enterprise SaaS, cross-platform client software, fintech advisor tools; 7 = adjacent tech domain; 5 = consumer tech; ≤3 = unrelated vertical |

**Final score = Σ (dimension_score × weight).** Keep only rows where `final_score > 7.0`. No rubric dimension can be scored higher than the rubric anchor supports — the orchestrator prompt explicitly forbids score inflation and requires a one-sentence justification per dimension, stored in `score_breakdown`.

---

## 8. Duplicate Logic

**Primary duplicate key** (exact match):
```
dedup_key = sha1(
  lower(strip_punctuation(company))
  + "|" + lower(strip_seniority_prefix(role))   // strips "Sr.", "Senior", "Staff", etc.
  + "|" + canonicalize_location(location)        // "Austin, TX" == "Austin, Texas"
  + "|" + apply_link_domain                      // greenhouse.io, lever.co, company.com
)
```

**Near-duplicate detection** (runs after primary key dedup):
- Same `company` AND
- Title Levenshtein ratio ≥ 0.85 AND
- Same canonical location AND
- `posted_date` within 48h of each other

When a near-duplicate is found across sources (LinkedIn + company site), merge into one row:
- Prefer the **company career site URL** as `apply_link`
- Set `source = "both"`
- Union the `source_urls` array

Before inserting any new row, check the tracker for an existing `dedup_key`. If found, update `source_urls` and `updated_at` only — never overwrite your `status`, `notes`, or `date_applied`.

---

## 9. Hiring Manager / Leader Discovery

Strict rule: **never invent a name**. If evidence is weak, return `Unclear`.

Lookup order per shortlisted role:

1. Parse the job posting for "Reports to X" or "You'll work with X, Head of Y" — if a specific name + title is given, record it with the posting URL as source.
2. LinkedIn search (via Apify or web_search) for: `site:linkedin.com/in "[Company]" ("Head of Product" OR "Director of Product" OR "VP Product" OR "Head of AI")` — filter to people currently at the company per their profile.
3. Company website: About, Team, Leadership, Engineering Blog — look for the relevant org leader.
4. If the role is on a specific product (e.g. "AI Platform"), prefer the leader of that product area over a generic Chief Product Officer.
5. If 2+ plausible candidates exist and no signal disambiguates, record `Unclear` and list candidates in `notes`.

Record `hiring_manager_source` as a public URL for every non-`Unclear` entry. Entries without a verifiable source must be `Unclear`.

---

## 10. Daily Automation Flow

```
07:00  Scheduler fires
07:00  Orchestrator loads resume profile from cache
07:01  Google Sub-Agent runs 5–8 queries, fetches postings  → ~30–80 raw results
07:03  LinkedIn Sub-Agent runs Apify actor, 24h filter      → ~50–150 raw results
07:06  Merge + normalize (company names, locations, titles)
07:07  Dedup pass 1 (primary key)
07:07  Dedup pass 2 (fuzzy, cross-source)                   → ~80–150 unique
07:10  Scoring Sub-Agent scores each role (strict rubric)
07:12  Filter: keep score > 7
07:12  Sort: posted_date DESC, fit_score DESC
07:12  Take top 10
07:13  Hiring Manager Finder runs on the top 10 only
07:15  Upsert into tracker, status = "needs_review"
07:15  Notification: email / Slack / dashboard link with today's queue
--
YOU:   Review the queue, mark each as approved_to_apply / rejected / saved_for_later
YOU:   Hit "apply" manually on roles you approve
AGENT: Only after you mark "applied" in the tracker, updates status and date_applied
```

Agent never sends an application, never emails a hiring manager, never marks a job applied on its own.

---

## 11. Manual Approval Workflow

Every new role enters the tracker with `status = "needs_review"`. The review queue has four terminal states:

| State | Who sets it | Effect |
|---|---|---|
| `approved_to_apply` | You | Role moves to top of your "apply today" view. Agent does **not** auto-apply. You submit manually; agent then sets `status=applied, date_applied=now()`. |
| `rejected` | You | Role archived. Dedup key retained so it won't re-enter the queue. |
| `saved_for_later` | You | Stays in tracker, resurfaces if a similar role posts in the next 14 days. |
| `needs_review` | Agent (default) | Awaiting your decision. |

The review UI (Airtable view, Google Sheet with filter, or small dashboard) shows: all `needs_review` rows sorted by `posted_date DESC, fit_score DESC`, with one-click state changes and a link to `apply_link`. Every morning you get one notification; everything else is pull.

---

## 12. Sample Output Table (top 10 view)

This is the format the agent presents each morning. Actual contents come from the day's run — the table below is an **illustrative sample** for layout only.

| # | Role | Company | Posted | Source | Fit Score | Apply Link |
|---|---|---|---|---|---|---|
| 1 | Senior AI Product Manager, Platform | Databricks | 2026-04-22 07h | Both | 9.2 | company-careers-url |
| 2 | Staff PM, Agentic Workflows | Snowflake | 2026-04-22 06h | Company site | 8.9 | company-careers-url |
| 3 | Senior Product Manager, AI Platform | Adobe | 2026-04-22 05h | LinkedIn | 8.7 | linkedin-url |
| 4 | Sr. PM, Enterprise AI | ServiceNow | 2026-04-22 04h | Both | 8.5 | company-careers-url |
| 5 | Principal PM, LLM Developer Tools | Nvidia | 2026-04-22 03h | Company site | 8.3 | company-careers-url |
| 6 | Senior PM, Platform | Atlassian | 2026-04-22 02h | LinkedIn | 7.9 | linkedin-url |
| 7 | PM, AI/ML Infrastructure | Cloudflare | 2026-04-21 23h | Company site | 7.7 | company-careers-url |
| 8 | Senior PM, Copilot Platform | Microsoft | 2026-04-21 21h | Both | 7.6 | company-careers-url |
| 9 | Sr. PM, AI Products | Intuit | 2026-04-21 19h | LinkedIn | 7.4 | linkedin-url |
| 10 | AI Product Manager | MongoDB | 2026-04-21 17h | Company site | 7.2 | company-careers-url |

Sort rule: `posted_date DESC` first, then `fit_score DESC`.

---

## 13. Operational Guardrails

- **Recommendation-only mode is hard-coded.** The orchestrator prompt forbids any tool call that would submit a form, send a message, or connect on LinkedIn. Application submission is a manual human step.
- **No fabricated data.** Hiring manager names must be backed by a URL or set to `Unclear`.
- **Audit trail.** Every row stores the raw source URLs and the score breakdown so any decision can be traced.
- **Rate limits.** Apify runs are throttled, Google searches are batched, LinkedIn profile lookups are capped at the top-10 shortlist to minimize scraping footprint.
- **Public info only.** The agent does not use paid data brokers, leaked datasets, or any private data source.
- **Resume privacy.** Your resume stays local — it is never uploaded to third-party job sites by the agent.

---

## 14. Build Sequence (recommended)

1. **Week 1:** Resume profile JSON + SQLite tracker schema + manual Google search → scoring prompt → end-to-end dry run on 10 roles.
2. **Week 2:** Add Apify LinkedIn scraper + dedup logic.
3. **Week 3:** Add hiring manager discovery + review queue UI (Airtable is fastest).
4. **Week 4:** Wrap in scheduler, add notifications, run daily for a week and tune scoring anchors.
