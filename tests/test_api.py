from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from jobradar import db
from jobradar.api import create_app
from jobradar.cli import serve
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
    assert [(m["key"], m["profiles"]) for m in body["matches"]] == [
        ("lever/both", ["it", "service"]),
        ("lever/old", ["service"]),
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


def test_tracking_a_match_keeps_its_details_and_history(client):
    saved = client.post("/api/applications", json={"job_key": "lever/both", "status": "saved"}).json()
    assert (saved["title"], saved["company"], saved["status"]) == ("IT Support Specialist", "acme", "saved")

    again = client.post("/api/applications", json={"job_key": "lever/both", "status": "applied"}).json()
    assert again["id"] == saved["id"]

    changed = client.patch(f"/api/applications/{saved['id']}", json={"notes": "Call on Monday"}).json()
    assert (changed["notes"], changed["status"]) == ("Call on Monday", "applied")
    assert [e["status"] for e in changed["events"]] == ["saved", "applied"]
    assert client.get("/api/applications").json() == [changed]


def test_adding_a_job_by_hand(client):
    job = {"title": "Support Agent", "company": "Example", "url": "https://example.com/job", "status": "applied"}
    first = client.post("/api/applications", json=job).json()
    second = client.post("/api/applications", json=job).json()
    assert first["job_key"] is None and first["id"] != second["id"]
    assert client.delete(f"/api/applications/{first['id']}").status_code == 204
    assert [a["id"] for a in client.get("/api/applications").json()] == [second["id"]]


@pytest.mark.parametrize("change", [{"url": "javascript:alert(1)"}, {"title": "  "}, {"status": "maybe"}])
def test_bad_input_is_refused(client, change):
    job = {"title": "Agent", "company": "Example", "url": "https://example.com/job", "status": "saved"}
    assert client.post("/api/applications", json=job | change).status_code == 422
    assert client.get("/api/applications").json() == []


def test_unknown_ids_are_404(client):
    assert client.post("/api/applications", json={"job_key": "lever/nope", "status": "saved"}).status_code == 404
    assert client.patch("/api/applications/99", json={"status": "saved"}).status_code == 404
    assert client.delete("/api/applications/99").status_code == 404


def test_requests_through_another_domain_are_refused(client):
    assert client.get("/api/applications", headers={"Host": "evil.example"}).status_code == 400

def test_password_guards_every_address(tmp_path):
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "index.html").write_text("the page")
    app = create_app(CONFIG, tmp_path / "test.db", tmp_path / "web", "a long pass phrase", ("jobs.example",))
    client = TestClient(app, base_url="https://jobs.example")
    for path in ("/", "/api/matches", "/api/applications", "/docs", "/openapi.json"):
        assert client.get(path).status_code == 401
        assert client.get(path, auth=("me", "wrong")).status_code == 401
    assert client.get("/", headers={"Authorization": "Basic !!!"}).status_code == 401
    assert client.get("/", auth=("me", "a long pass phrase")).text == "the page"
    assert client.get("/api/applications", auth=("me", "a long pass phrase")).json() == []


def test_public_server_needs_a_long_password(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "web" / "dist").mkdir(parents=True)
    monkeypatch.setenv("JOBRADAR_PASSWORD", "short")
    assert serve(CONFIG, "test.db", "0.0.0.0", 8000, 0) == 1
    assert "20 characters" in capsys.readouterr().err