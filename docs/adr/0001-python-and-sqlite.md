# 1. Start with Python and SQLite

Date: 2026-12-29. Status: accepted for the first version.

## Context

The tool has to help with a real job search quickly. One person runs it on one
Windows computer. A web API and dashboard are planned for later.

## Options

- **PostgreSQL from the start.** Handles many users and heavy writes, but needs a
  database server installed and running.
- **SQLite.** One file, built into Python. Only one process can write at a time.

## Decision

Python with SQLite, using plain SQL and no ORM. Only `db.py` contains SQL.

## Consequences

- Nothing to set up, and tests use a temporary in-memory database.
- Downloads run in parallel, but all writes happen on one thread.
- Move to PostgreSQL when the app is hosted or several processes need to write.
  The upsert syntax is nearly the same; the main change is in `db.py`.
