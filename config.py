import os

ROOT = os.path.dirname(__file__)
DB_PATH = os.path.join(ROOT, "data", "tracker.db")
XLSX_PATH = os.path.join(ROOT, "data", "job_tracker.xlsx")
PROFILE_PATH = os.path.join(ROOT, "profile.json")
WORKFLOWS_DIR = os.path.join(ROOT, "workflows")

ORCHESTRATOR_MODEL = "claude-sonnet-4-6"
SCORER_MODEL = "claude-sonnet-4-6"
SEARCH_MODEL = "claude-sonnet-4-6"

TOP_N = 10
MIN_SCORE = 7.0

BLOCKED_COMPANIES = {
    "tesla", "tesla motors", "tesla inc",
    "spacex", "space exploration technologies",
    "neuralink",
    "the boring company", "boring company",
    "xai", "xai corp", "x.ai",
    "oracle", "oracle corporation",
    "ibm", "international business machines",
    "visa", "visa inc", "visa international",
}

SEARCH_QUERIES = [
    # AI-specific PM titles
    '"AI Product Manager" site:greenhouse.io',
    '"Senior Product Manager" "LLM" OR "RAG" OR "agentic" site:greenhouse.io',
    '"Product Manager" "AI" site:lever.co OR site:ashbyhq.com',
    '"AI Product Manager" "Databricks" OR "Anthropic" OR "OpenAI" OR "Adobe" OR "Salesforce" OR "Snowflake" OR "Nvidia" OR "Google" OR "Meta" OR "Microsoft" OR "Amazon"',
    '"Senior Product Manager" "platform" "AI" site:greenhouse.io',
    '"Staff Product Manager" "AI" OR "LLM" OR "machine learning"',
    '"Principal Product Manager" "AI" OR "LLM" OR "agentic"',
    # Broader enterprise PM titles that match the candidate's background
    '"Product Management Senior Advisor" "technology" OR "AI" OR "enterprise" OR "software"',
    '"Product Management Consultant" "AI" OR "technology" OR "enterprise" OR "platform"',
    '"Senior Product Manager" "enterprise" OR "platform" site:lever.co OR site:ashbyhq.com',
    '"Product Manager" "enterprise" "AI" OR "machine learning" site:greenhouse.io',
]

SCORING_WEIGHTS = {
    "title_match": 0.22,
    "responsibility_match": 0.28,
    "skill_match": 0.22,
    "seniority_match": 0.11,
    "domain_match": 0.17,
}
