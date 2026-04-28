import hashlib
import re
from difflib import SequenceMatcher
from urllib.parse import urlparse


_SENIORITY_PREFIXES = re.compile(
    r"\b(sr|senior|staff|principal|lead|junior|jr|associate|mid|ii|iii)\.?(?=\s|$|,)",
    re.IGNORECASE,
)

_PUNCTUATION = re.compile(r"[^\w\s]")


def _normalize(text: str) -> str:
    text = text.lower().strip()
    text = _PUNCTUATION.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _strip_seniority(title: str) -> str:
    return _SENIORITY_PREFIXES.sub("", title).strip()


def _canonicalize_location(location: str) -> str:
    loc = location.lower().strip()
    replacements = {
        "texas": "tx", "california": "ca", "new york": "ny",
        "washington": "wa", "illinois": "il", "georgia": "ga",
        "remote - us": "remote", "remote, us": "remote", "united states": "remote",
    }
    for long, short in replacements.items():
        loc = loc.replace(long, short)
    return loc.strip()


def _apply_link_domain(url: str) -> str:
    if not url:
        return ""
    try:
        return urlparse(url).netloc.lower().replace("www.", "")
    except Exception:
        return ""


def make_dedup_key(company: str, role: str, location: str, apply_link: str) -> str:
    parts = "|".join([
        _normalize(company),
        _normalize(_strip_seniority(role)),
        _canonicalize_location(location),
        _apply_link_domain(apply_link),
    ])
    return hashlib.sha1(parts.encode()).hexdigest()


def is_near_duplicate(a: dict, b: dict) -> bool:
    if _normalize(a["company"]) != _normalize(b["company"]):
        return False

    ratio = SequenceMatcher(None, a["role"].lower(), b["role"].lower()).ratio()
    if ratio < 0.85:
        return False

    if _canonicalize_location(a.get("location", "")) != _canonicalize_location(b.get("location", "")):
        return False

    return True


def dedup_jobs(jobs: list[dict]) -> list[dict]:
    seen_keys: set[str] = set()
    unique: list[dict] = []

    for job in jobs:
        key = job.get("dedup_key") or make_dedup_key(
            job["company"], job["role"], job.get("location", ""), job.get("apply_link", "")
        )
        job["dedup_key"] = key

        if key in seen_keys:
            continue

        # Near-duplicate check against already-accepted jobs
        near_dup = next((u for u in unique if is_near_duplicate(job, u)), None)
        if near_dup:
            # Merge source_urls, prefer company career site URL
            existing_urls = near_dup.get("source_urls", [])
            new_urls = list(set(existing_urls + job.get("source_urls", [])))
            near_dup["source_urls"] = new_urls
            near_dup["source"] = "both"
            # Prefer non-LinkedIn apply link
            if "linkedin.com" in (near_dup.get("apply_link") or "") and job.get("apply_link"):
                near_dup["apply_link"] = job["apply_link"]
            seen_keys.add(key)
            continue

        seen_keys.add(key)
        unique.append(job)

    return unique
