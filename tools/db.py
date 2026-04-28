import sqlite3
import json
from datetime import datetime, timezone
from config import DB_PATH


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id                    TEXT PRIMARY KEY,
            dedup_key             TEXT UNIQUE NOT NULL,
            role                  TEXT NOT NULL,
            role_raw              TEXT,
            company               TEXT NOT NULL,
            requisition_id        TEXT DEFAULT '',
            location              TEXT,
            posted_date           TEXT,
            first_seen            TEXT NOT NULL,
            source                TEXT DEFAULT 'google',
            source_urls           TEXT DEFAULT '[]',
            apply_link            TEXT,
            fit_score             REAL,
            score_breakdown       TEXT DEFAULT '{}',
            hiring_manager        TEXT DEFAULT 'Unclear',
            hiring_manager_source TEXT,
            status                TEXT DEFAULT 'needs_review',
            date_applied          TEXT,
            contact_status        TEXT DEFAULT 'none',
            notes                 TEXT,
            updated_at            TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_dedup_key ON jobs(dedup_key);
        CREATE INDEX IF NOT EXISTS idx_status    ON jobs(status);
        CREATE INDEX IF NOT EXISTS idx_fit_score ON jobs(fit_score);
    """)
    # Migration for existing DBs created before requisition_id was added
    try:
        conn.execute("ALTER TABLE jobs ADD COLUMN requisition_id TEXT DEFAULT ''")
    except sqlite3.OperationalError:
        pass  # column already exists
    conn.commit()
    conn.close()


def upsert_job(job: dict):
    now = datetime.now(timezone.utc).isoformat()
    conn = get_conn()
    existing = conn.execute(
        "SELECT id, source_urls FROM jobs WHERE dedup_key = ?", (job["dedup_key"],)
    ).fetchone()

    if existing:
        # Merge source_urls, preserve status/notes/date_applied
        existing_urls = json.loads(existing["source_urls"])
        new_urls = list(set(existing_urls + job.get("source_urls", [])))
        conn.execute(
            "UPDATE jobs SET source_urls=?, updated_at=? WHERE dedup_key=?",
            (json.dumps(new_urls), now, job["dedup_key"]),
        )
    else:
        conn.execute(
            """INSERT INTO jobs (
                id, dedup_key, role, role_raw, company, requisition_id, location,
                posted_date, first_seen, source, source_urls, apply_link,
                fit_score, score_breakdown,
                status, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                job["id"],
                job["dedup_key"],
                job["role"],
                job.get("role_raw", job["role"]),
                job["company"],
                job.get("requisition_id", ""),
                job.get("location", ""),
                job.get("posted_date", ""),
                now,
                job.get("source", "google"),
                json.dumps(job.get("source_urls", [])),
                job.get("apply_link", ""),
                job.get("fit_score"),
                json.dumps(job.get("score_breakdown", {})),
                "needs_review",
                now,
            ),
        )
    conn.commit()
    conn.close()


def get_needs_review():
    conn = get_conn()
    rows = conn.execute(
        """SELECT * FROM jobs WHERE status='needs_review'
           ORDER BY posted_date DESC, fit_score DESC"""
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def update_status(job_id: str, status: str):
    now = datetime.now(timezone.utc).isoformat()
    conn = get_conn()
    conn.execute(
        "UPDATE jobs SET status=?, updated_at=? WHERE id=?", (status, now, job_id)
    )
    conn.commit()
    conn.close()
