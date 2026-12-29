"""SQLite storage. A job counts as open if its board's last successful fetch still listed it."""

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
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    PRIMARY KEY (source, board, external_id)
);
"""

JOB_COLUMNS = [f.name for f in fields(Job)]


def connect(path: str | Path) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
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
                    posted_at = excluded.posted_at, last_seen = excluded.last_seen""",
            [asdict(job) | {"now": now} for job in jobs],
        )
        conn.execute(
            """INSERT INTO boards VALUES (?, ?, ?)
               ON CONFLICT (source, board) DO UPDATE SET last_success = excluded.last_success""",
            (source, board, now),
        )
        return conn.execute(count, (source, board)).fetchone()[0] - before


def last_fetched(conn: sqlite3.Connection) -> str | None:
    return conn.execute("SELECT MAX(last_success) FROM boards").fetchone()[0]


def open_jobs(conn: sqlite3.Connection, posted_since: str) -> list[Job]:
    rows = conn.execute(
        f"""SELECT {", ".join("jobs." + c for c in JOB_COLUMNS)}
            FROM jobs JOIN boards USING (source, board)
            WHERE jobs.last_seen = boards.last_success AND posted_at >= ?""",
        (posted_since,),
    )
    return [Job(**row) for row in rows]
