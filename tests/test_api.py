from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from jobradar import db
from jobradar.api import create_app
from jobradar.sources import Job

CONFIG = {
    "preferences": {"max_years_experience": 3, "local_places": [], "exclude_titles": ["senior"]},
    "profiles": {
        "it": {"label": "IT support", "titles": ["it support"]},
        "service": {"titles": ["support specialist", "customer support"]},
    },
}


def job(external_id, title, days_old):
    posted = (datetime.now(UTC) - timedelta(days=days_old)).isoformat(timespec="seconds")
    return Job("lever", "acme", external_id, title, "Remote - US", "", "remote",
               f"https://example.com/{external_id}", "", posted)


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "jobs.db"
    conn = db.connect(path)
    db.save_board(conn, "lever", "acme", [
        job("old", "Customer Support Agent", 20),
        job("both", "IT Support Specialist", 1),
        job("senior", "Senior IT Support Specialist", 1),
    ], "2026-01-01T00:00:00+00:00")
    conn.close()
    return TestClient(create_app(CONFIG, path, tmp_path / "not-built"))


def test_job_in_two_profiles_is_listed_once_and_best_comes_first(client):
    body = client.get("/api/matches").json()
    assert [(m["id"], m["profiles"]) for m in body["matches"]] == [
        ("lever/acme/both", ["it", "service"]),
        ("lever/acme/old", ["service"]),
    ]
    assert body["profiles"] == {"it": "IT support", "service": "service"}
    assert body["last_fetched"].startswith("2026-01-01")


def test_days_filter(client):
    assert len(client.get("/api/matches?days=7").json()["matches"]) == 1
    assert client.get("/api/matches?days=0").status_code == 422


def test_empty_database(tmp_path):
    client = TestClient(create_app(CONFIG, tmp_path / "new.db", tmp_path / "not-built"))
    body = client.get("/api/matches").json()
    assert (body["last_fetched"], body["matches"]) == (None, [])
