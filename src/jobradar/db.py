"""SQLite storage. A job counts as open if its board's last successful fetch still listed it.

A job with an expiry date is open until then instead. It comes from a search that only returns
the newest jobs, so dropping off that list does not mean it closed.

Applications keep their own copy of the job's details, so they survive the job closing.
"""

import sqlite3
from dataclasses import asdict, fields
from pathlib import Path

from jobradar.sources import Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS boards (
    source TEXT NOT NULL,
    board TEXT NOT NULL,
    last_success TEXT NOT NULL,
    PRIMARY KEY (source, board)
);
CREATE TABLE IF NOT EXISTS jobs (
    source TEXT NOT NULL,
    board TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    location TEXT NOT NULL,
    country TEXT NOT NULL,
    workplace TEXT NOT NULL,
    url TEXT NOT NULL,
    description TEXT NOT NULL,
    posted_at TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    salary TEXT NOT NULL DEFAULT '',
    expires_at TEXT NOT NULL DEFAULT '',
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    PRIMARY KEY (source, board, external_id)
);
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    job_key TEXT UNIQUE,  -- empty for jobs the owner added by hand
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL,
    url TEXT NOT NULL,
    status TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS application_events (
    application_id INTEGER NOT NULL REFERENCES applications (id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    at TEXT NOT NULL
);
"""

JOB_COLUMNS = [f.name for f in fields(Job)]


def connect(path: str | Path) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    # FastAPI may move a request between threads, but only one ever uses the connection at a time.
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    # Databases made before these columns existed.
    existing = {row["name"] for row in conn.execute("PRAGMA table_info(jobs)")}
    for column in {"company", "salary", "expires_at"} - existing:
        conn.execute(f"ALTER TABLE jobs ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    return conn


def save_board(conn: sqlite3.Connection, source: str, board: str, jobs: list[Job], now: str) -> int:
    """Save one successful fetch in a single transaction. Returns how many jobs are new."""
    count = "SELECT COUNT(*) FROM jobs WHERE source = ? AND board = ?"
    with conn:
        before = conn.execute(count, (source, board)).fetchone()[0]
        conn.executemany(
            f"""INSERT INTO jobs ({", ".join(JOB_COLUMNS)}, first_seen, last_seen)
                VALUES ({", ".join(":" + c for c in JOB_COLUMNS)}, :now, :now)
                ON CONFLICT (source, board, external_id) DO UPDATE SET
                    title = excluded.title, location = excluded.location,
                    country = excluded.country, workplace = excluded.workplace,
                    url = excluded.url, description = excluded.description,
                    posted_at = excluded.posted_at, company = excluded.company,
                    salary = excluded.salary, expires_at = excluded.expires_at, last_seen = excluded.last_seen""",
            [asdict(job) | {"now": now} for job in jobs],
        )
        conn.execute(
            """INSERT INTO boards VALUES (?, ?, ?)
               ON CONFLICT (source, board) DO UPDATE SET last_success = excluded.last_success""",
            (source, board, now),
        )
        return conn.execute(count, (source, board)).fetchone()[0] - before


def keep_only(conn: sqlite3.Connection, boards: list[tuple[str, str]]) -> None:
    """Forget boards taken out of the settings, so their jobs stop showing. Applications stay."""
    with conn:
        conn.executemany("DELETE FROM boards WHERE source = ? AND board = ?", board_times(conn).keys() - set(boards))


def board_times(conn: sqlite3.Connection) -> dict[tuple[str, str], str]:
    """When each board last downloaded successfully."""
    return {(r["source"], r["board"]): r["last_success"] for r in conn.execute("SELECT * FROM boards")}


def last_fetched(conn: sqlite3.Connection) -> str | None:
    return conn.execute("SELECT MAX(last_success) FROM boards").fetchone()[0]


def open_jobs(conn: sqlite3.Connection, posted_since: str) -> list[Job]:
    rows = conn.execute(
        f"""SELECT {", ".join("jobs." + c for c in JOB_COLUMNS)}
            FROM jobs JOIN boards USING (source, board)
            WHERE posted_at >= ? AND CASE expires_at
                WHEN '' THEN jobs.last_seen = boards.last_success
                ELSE expires_at > strftime('%Y-%m-%dT%H:%M:%S+00:00', 'now') END
            GROUP BY source, external_id  -- one job can turn up in several searches
            """,
        (posted_since,),
    )
    return [Job(**row) for row in rows]


def find_job(conn: sqlite3.Connection, key: str) -> Job | None:
    source, _, external_id = key.partition("/")
    row = conn.execute(
        f"SELECT {', '.join(JOB_COLUMNS)} FROM jobs WHERE source = ? AND external_id = ?",
        (source, external_id),
    ).fetchone()
    return Job(**row) if row else None


def applications(conn: sqlite3.Connection) -> list[dict]:
    """Every tracked job with its status history, most recently changed first."""
    found = {row["id"]: dict(row) | {"events": []} for row in conn.execute("SELECT * FROM applications")}
    for event in conn.execute("SELECT * FROM application_events ORDER BY rowid"):
        found[event["application_id"]]["events"].append({"status": event["status"], "at": event["at"]})
    return sorted(found.values(), key=lambda a: a["events"][-1]["at"], reverse=True)


def add_application(conn: sqlite3.Connection, details: dict, status: str, now: str) -> int:
    """Track a job. Tracking the same job again only changes its status."""
    with conn:
        existing = conn.execute(
            "SELECT id FROM applications WHERE job_key = ?", (details["job_key"],)
        ).fetchone()
        if existing:
            _set_status(conn, existing["id"], status, now)
            return existing["id"]
        new_id = conn.execute(
            """INSERT INTO applications (job_key, title, company, location, url, status)
               VALUES (:job_key, :title, :company, :location, :url, :status)""",
            details | {"status": status},
        ).lastrowid
        conn.execute("INSERT INTO application_events VALUES (?, ?, ?)", (new_id, status, now))
        return new_id


def update_application(
    conn: sqlite3.Connection, application_id: int, status: str | None, notes: str | None, now: str
) -> bool:
    """Returns False when there is no such application."""
    with conn:
        if not conn.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            return False
        if status is not None:
            _set_status(conn, application_id, status, now)
        if notes is not None:
            conn.execute("UPDATE applications SET notes = ? WHERE id = ?", (notes, application_id))
        return True


def _set_status(conn: sqlite3.Connection, application_id: int, status: str, now: str) -> None:
    changed = conn.execute(
        "UPDATE applications SET status = ? WHERE id = ? AND status <> ?", (status, application_id, status)
    ).rowcount
    if changed:
        conn.execute("INSERT INTO application_events VALUES (?, ?, ?)", (application_id, status, now))


def delete_application(conn: sqlite3.Connection, application_id: int) -> bool:
    with conn:
        return conn.execute("DELETE FROM applications WHERE id = ?", (application_id,)).rowcount > 0