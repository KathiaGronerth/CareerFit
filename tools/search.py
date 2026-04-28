import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import anthropic
import requests
from config import SEARCH_MODEL, SEARCH_QUERIES, BLOCKED_COMPANIES


_BLOCK_SET = BLOCKED_COMPANIES
_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)

# ATS URL patterns used as a fallback when Claude can't read a req ID from the page
_REQ_PATTERNS = [
    re.compile(r"greenhouse\.io/[^/]+/jobs/(\d+)",      re.I),
    re.compile(r"boards\.greenhouse\.io/[^/]+/jobs/(\d+)", re.I),
    re.compile(r"jobs\.lever\.co/[^/]+/([a-z0-9\-]+)",  re.I),
    re.compile(r"ashbyhq\.com/[^/]+/([a-z0-9\-]+)",     re.I),
    re.compile(r"/(JR\d{5,})",                          re.I),  # Microsoft / Adobe
    re.compile(r"/(R-\d{5,})",                          re.I),  # Workday
    re.compile(r"[?&](?:jobId|reqId|requisitionId)=([A-Za-z0-9\-_]+)", re.I),
]


def _is_blocked(company: str) -> bool:
    return company.lower().strip() in _BLOCK_SET


def _extract_req_id_from_url(url: str) -> str:
    if not url:
        return ""
    for pat in _REQ_PATTERNS:
        m = pat.search(url)
        if m:
            return m.group(1)
    return ""


def _validate_url(url: str, timeout: int = 8) -> bool:
    """Returns True if URL resolves to a 2xx/3xx response (or 403 = likely bot-wall)."""
    if not url or not url.startswith(("http://", "https://")):
        return False
    headers = {"User-Agent": _UA}
    try:
        r = requests.head(url, timeout=timeout, allow_redirects=True, headers=headers)
        # Some sites disallow HEAD — fall back to a streamed GET
        if r.status_code == 405:
            r = requests.get(url, timeout=timeout, allow_redirects=True, headers=headers, stream=True)
            r.close()
        # 403 usually means bot-protection, not a missing page — keep it
        return r.status_code < 400 or r.status_code == 403
    except requests.RequestException:
        return False


def _validate_jobs(jobs: list[dict], max_workers: int = 10) -> list[dict]:
    if not jobs:
        return jobs
    print(f"  [search] Validating {len(jobs)} apply_link URLs...")
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = list(pool.map(lambda j: _validate_url(j.get("apply_link", "")), jobs))
    valid = [j for j, ok in zip(jobs, results) if ok]
    dropped = len(jobs) - len(valid)
    if dropped:
        print(f"  [search] Dropped {dropped} jobs with 404 / broken URLs")
    return valid


def _extract_json_array(text: str) -> list:
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if not match:
        return []
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return []


def run_search(client: anthropic.Anthropic) -> list[dict]:
    # Hard date floor: Google's `after:` operator returns results indexed on or after this date.
    # Using yesterday (T-1) captures the full "last 24 hours" window even across timezones.
    since = (date.today() - timedelta(days=1)).isoformat()
    today = date.today().isoformat()

    # Append date operator to every query so the filter lives at the search layer, not just the prompt.
    queries_block = "\n".join(f'- {q} after:{since}' for q in SEARCH_QUERIES)

    system = (
        "You are a job-search assistant. Your only job is to use web_search to find "
        "AI Product Manager job postings and return them as a JSON array. "
        "Search carefully and extract real postings — do not fabricate any results. "
        "Return ONLY a raw JSON array with no markdown fences or extra text."
    )

    user_prompt = f"""Search for AI Product Manager job postings published in the last 24 hours (on or after {since}).

Today is {today}. Run web_search for EACH query below exactly as written — the `after:{since}`
operator is a HARD date filter that excludes older results at the search level:
{queries_block}

For every real job posting you find, extract:
- title: exact job title
- company: company name
- location: city, state or "Remote" or "Remote - US"
- posted_date: when posted, in ISO format if possible (e.g. "{today}") or a relative phrase ("2 hours ago")
- description: key responsibilities and requirements (up to 400 characters)
- apply_link: direct URL to the job posting (the real posting URL, NOT a Google-cache or search-result redirect)
- requisition_id: the job requisition / req ID / job ID visible on the page or in the URL (e.g. "JR12345", "R-56789", "4567890") — empty string if none

Rules:
- Only include real postings you actually found via web_search
- Only include roles in the United States
- Only include Senior, Staff, Principal, or Lead level roles (or "Product Management Senior Advisor" / "Product Management Consultant" at tech companies)
- Skip internships, contract-only, and non-PM roles
- If web_search returns a result whose page_age or visible posting date is clearly older than {since}, DROP it — do not include it
- Return a single JSON array of all results combined across all queries"""

    response = client.messages.create(
        model=SEARCH_MODEL,
        max_tokens=8000,
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        tools=[{"type": "web_search_20250305", "name": "web_search"}],
        messages=[{"role": "user", "content": user_prompt}],
    )

    # Collect all text from the response content blocks
    output_text = ""
    for block in response.content:
        if hasattr(block, "text"):
            output_text += block.text

    raw_jobs = _extract_json_array(output_text)

    # Filter blocked companies
    jobs = []
    for job in raw_jobs:
        company = job.get("company", "")
        if _is_blocked(company):
            print(f"  [blocklist] Skipping: {company}")
            continue
        apply_link = job.get("apply_link", "").strip()
        req_id = (job.get("requisition_id", "") or "").strip()
        if not req_id:
            req_id = _extract_req_id_from_url(apply_link)
        jobs.append({
            "role": job.get("title", "").strip(),
            "role_raw": job.get("title", "").strip(),
            "company": company.strip(),
            "location": job.get("location", "").strip(),
            "posted_date": job.get("posted_date", "").strip(),
            "description": job.get("description", "").strip(),
            "apply_link": apply_link,
            "requisition_id": req_id,
            "source": "google",
            "source_urls": [apply_link] if apply_link else [],
        })

    print(f"  [search] Found {len(raw_jobs)} raw results → {len(jobs)} after blocklist filter")

    # Drop jobs whose apply_link returns 404 / connection error
    jobs = _validate_jobs(jobs)

    print(f"  [search] → {len(jobs)} jobs with working apply links")
    return jobs
