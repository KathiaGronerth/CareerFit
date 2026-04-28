# Workflow: Search for Roles

## Goal
Discover product-management roles posted in the last 24 hours that align with the candidate's AI / enterprise platform background.

## Inputs
- Candidate profile (`profile.json`) — only used to bias filtering downstream; queries are static here.
- `BLOCKED_COMPANIES` from `config.py`.

## Tool
`tools/search.py` — wraps Anthropic's `web_search` tool. Runs each query in parallel, parses results into job dicts.

## Constraints
- **Time window:** last 24 hours only.
- **Geography:** USA, remote-USA, or hybrid.
- **Blocklist:** filter out any company in `BLOCKED_COMPANIES` (Tesla, SpaceX, Neuralink, The Boring Company, xAI, Oracle, IBM, Visa).

## Queries (source of truth)
```
"AI Product Manager" site:greenhouse.io
"Senior Product Manager" "LLM" OR "RAG" OR "agentic" site:greenhouse.io
"Product Manager" "AI" site:lever.co OR site:ashbyhq.com
"AI Product Manager" "Databricks" OR "Anthropic" OR "OpenAI" OR "Adobe" OR "Salesforce" OR "Snowflake" OR "Nvidia" OR "Google" OR "Meta" OR "Microsoft" OR "Amazon"
"Senior Product Manager" "platform" "AI" site:greenhouse.io
"Staff Product Manager" "AI" OR "LLM" OR "machine learning"
"Principal Product Manager" "AI" OR "LLM" OR "agentic"
"Product Management Senior Advisor" "technology" OR "AI" OR "enterprise" OR "software"
"Product Management Consultant" "AI" OR "technology" OR "enterprise" OR "platform"
"Senior Product Manager" "enterprise" OR "platform" site:lever.co OR site:ashbyhq.com
"Product Manager" "enterprise" "AI" OR "machine learning" site:greenhouse.io
```

These are mirrored in `config.SEARCH_QUERIES` for the runtime tool. To change queries, edit **both** here (canonical doc) and `config.py` (runtime). When they drift, this file wins and `config.py` should be updated.

## Output
List of job dicts: `{role, company, location, posted_date, description, source_urls, apply_link}`.

## Failure handling
- Empty result for a query: skip, continue.
- Search API failure: retry once, then fail the workflow (paid call — no silent loops).
- Stale results (>24h old): drop in dedup/filter step.
