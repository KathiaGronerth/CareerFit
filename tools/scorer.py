import json
import os
import re
import time
import anthropic
from config import SCORER_MODEL, SCORING_WEIGHTS, MIN_SCORE, WORKFLOWS_DIR

_RUBRIC_PATH = os.path.join(WORKFLOWS_DIR, "score_role.md")
_PROMPT_RE = re.compile(
    r"<!--\s*prompt:start\s*-->(.*?)<!--\s*prompt:end\s*-->",
    re.DOTALL,
)


def _load_system_prompt() -> str:
    with open(_RUBRIC_PATH, "r") as f:
        text = f.read()
    match = _PROMPT_RE.search(text)
    if not match:
        raise RuntimeError(
            f"No <!-- prompt:start --> / <!-- prompt:end --> markers in {_RUBRIC_PATH}"
        )
    return match.group(1).strip()


_SYSTEM = _load_system_prompt()


def _extract_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}


def score_job(client: anthropic.Anthropic, job: dict, profile: dict, cached_profile_str: str) -> dict:
    job_text = (
        f"Title: {job['role']}\n"
        f"Company: {job['company']}\n"
        f"Location: {job.get('location', '')}\n"
        f"Description: {job.get('description', '')}"
    )

    def _call():
        return client.messages.create(
            model=SCORER_MODEL,
            max_tokens=1024,
            system=[{"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}}],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": f"Candidate profile:\n{cached_profile_str}",
                            "cache_control": {"type": "ephemeral"},
                        },
                        {
                            "type": "text",
                            "text": f"Score this job posting:\n\n{job_text}",
                        },
                    ],
                }
            ],
        )

    # Retry on rate limit with exponential backoff
    for attempt in range(4):
        try:
            response = _call()
            break
        except anthropic.RateLimitError:
            wait = 15 * (2 ** attempt)  # 15, 30, 60, 120s
            print(f" [rate limit, waiting {wait}s]", end="", flush=True)
            time.sleep(wait)
    else:
        print(" [gave up after 4 retries]")
        return {"fit_score": 0.0, "score_breakdown": {}}

    raw = response.content[0].text if response.content else ""
    breakdown = _extract_json(raw)

    if not breakdown:
        return {"fit_score": 0.0, "score_breakdown": {}}

    # Recompute final score from weights to ensure correctness
    dims = ["title_match", "responsibility_match", "skill_match",
            "seniority_match", "domain_match"]
    computed = sum(
        breakdown.get(d, {}).get("score", 0) * SCORING_WEIGHTS[d]
        for d in dims
    )
    final = round(computed, 1)
    breakdown["final_score"] = final

    return {"fit_score": final, "score_breakdown": breakdown}


def score_jobs(client: anthropic.Anthropic, jobs: list[dict], profile: dict) -> list[dict]:
    cached_profile_str = json.dumps(profile, indent=2)
    scored = []
    for i, job in enumerate(jobs, 1):
        print(f"  [scorer] {i}/{len(jobs)} {job['role']} @ {job['company']} ...", end=" ", flush=True)
        result = score_job(client, job, profile, cached_profile_str)
        job.update(result)
        print(f"score={job['fit_score']}")
        scored.append(job)
    return scored
