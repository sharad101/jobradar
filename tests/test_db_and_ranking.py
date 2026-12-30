from dataclasses import replace
from datetime import UTC, datetime

import pytest

from jobradar import db
from jobradar.ranking import location_fit, match, years_required
from jobradar.sources import Job

NOW = datetime(2026, 1, 10, tzinfo=UTC)
JOB = Job("lever", "acme", "1", "IT Support Specialist", "Remote - US", "", "remote",
          "https://example.com/1", "1+ years of experience", "2026-01-08T00:00:00+00:00")
PREFERENCES = {"max_years_experience": 3, "local_places": ["New Jersey", "NJ"],
               "exclude_titles": ["senior", "manager"]}


def test_refetching_updates_instead_of_duplicating():
    conn = db.connect(":memory:")
    assert db.save_board(conn, "lever", "acme", [JOB], "t1") == 1
    assert db.save_board(conn, "lever", "acme", [replace(JOB, title="Renamed")], "t2") == 0
    [saved] = db.open_jobs(conn, "2026-01-01")
    assert saved.title == "Renamed"


def test_job_closes_only_when_its_own_board_stops_listing_it():
    conn = db.connect(":memory:")
    db.save_board(conn, "lever", "acme", [JOB], "t1")
    # Another board succeeds later; acme was not fetched, so its job stays open.
    db.save_board(conn, "lever", "other", [replace(JOB, board="other", external_id="2")], "t2")
    assert {j.board for j in db.open_jobs(conn, "2026-01-01")} == {"acme", "other"}
    db.save_board(conn, "lever", "acme", [], "t3")
    assert {j.board for j in db.open_jobs(conn, "2026-01-01")} == {"other"}


def test_jobs_from_a_board_no_longer_in_the_settings_are_not_shown():
    conn = db.connect(":memory:")
    db.save_board(conn, "lever", "acme", [JOB], "t1")
    db.save_board(conn, "lever", "other", [replace(JOB, board="other", external_id="2")], "t1")
    db.keep_only(conn, [("lever", "other"), ("lever", "not downloaded yet")])
    assert [j.board for j in db.open_jobs(conn, "2026-01-01")] == ["other"]


def test_job_with_an_expiry_date_stays_open_until_then():
    conn = db.connect(":memory:")
    current = replace(JOB, expires_at="2100-01-01T00:00:00+00:00")
    expired = replace(JOB, external_id="2", expires_at="2026-01-09T00:00:00+00:00")
    db.save_board(conn, "lever", "acme", [current, expired], "t1")
    db.save_board(conn, "lever", "acme", [], "t2")  # newer jobs pushed both off the list
    assert [j.external_id for j in db.open_jobs(conn, "2026-01-01")] == ["1"]


@pytest.mark.parametrize("location, country, workplace, fits", [
    ("Remote - US", "", "remote", True),
    ("Remote, Austin, TX", "", "remote", True),
    ("Remote, Global", "", "remote", True),
    ("Berlin", "US", "remote", True),
    ("Remote", "", "remote", True),
    ("Remote", "GB", "remote", False),
    ("Remote - India", "", "remote", False),
    ("Remote - Bangalore, IN", "", "remote", False),
    ("Newark, NJ", "", "onsite", True),
    ("Austin, TX", "US", "onsite", False),
])
def test_location(location, country, workplace, fits):
    job = replace(JOB, location=location, country=country, workplace=workplace)
    assert bool(location_fit(job, PREFERENCES["local_places"])) is fits


@pytest.mark.parametrize("text, years", [
    ("3-5 years of customer experience", 3),
    ("2+ years experience, and 4 years of Linux experience", 4),
    ("Four years of support experience", 4),
    ("Minimum four year's experience", 4),
    ("two (2) years of experience", 2),
    ("one to three years of experience", 1),
    ("A 2-year track record of experience", 2),
    ("Twenty-one years of experience", None),
    ("Our 30 years of industry experience", None),
    ("Benefits after 1 year", None),
])
def test_years_required(text, years):
    assert years_required(text) == years


def test_match_scores_and_explains():
    result = match(JOB, ["it support"], PREFERENCES, NOW)
    assert [(r.text, r.points) for r in result.reasons] == [
        ("Title has “it support”", 40), ("Remote, open to the US", 0), ("Posted 2 days ago", 20),
        ("Asks for 1 year of experience", 10),
    ]
    assert result.score == 70
    too_senior = match(replace(JOB, description="8 years experience"), ["it support"], PREFERENCES, NOW)
    assert too_senior.score == 30


def test_own_skills_raise_the_score_and_dealbreakers_lower_it():
    mine = PREFERENCES | {"skills": ["ticket", "dns", "sql"], "avoid_requirements": ["(P&C) license"]}
    plain = match(replace(JOB, description="Nothing relevant"), ["it support"], mine, NOW).score
    skilled = match(replace(JOB, description="Ticketing and DNS"), ["it support"], mine, NOW)
    assert skilled.score == plain + 8
    assert skilled.reasons[-1].text == "Uses your skills: ticket, dns"
    licensed = match(replace(JOB, description="An active (P&C) license"), ["it support"], mine, NOW)
    assert licensed.score == plain - 40


def test_avoided_titles_are_dropped():
    mine = PREFERENCES | {"avoid_titles": ["tax"]}
    assert match(replace(JOB, title="IT Support Tax Expert"), ["it support"], mine, NOW) is None


def test_job_found_by_two_searches_is_listed_once():
    conn = db.connect(":memory:")
    db.save_board(conn, "himalayas", "help desk", [replace(JOB, source="himalayas", board="help desk")], "t1")
    db.save_board(conn, "himalayas", "it support", [replace(JOB, source="himalayas", board="it support")], "t1")
    assert len(db.open_jobs(conn, "2026-01-01")) == 1


def test_older_database_gets_the_new_columns(tmp_path):
    path = tmp_path / "old.db"
    old = db.sqlite3.connect(path)
    old.executescript(db.SCHEMA.replace("    company TEXT NOT NULL DEFAULT '',\n", "", 1)
                      .replace("    salary TEXT NOT NULL DEFAULT '',\n", "")
                      .replace("    expires_at TEXT NOT NULL DEFAULT '',\n", ""))
    old.close()
    conn = db.connect(path)
    assert db.save_board(conn, "lever", "acme", [JOB], "t1") == 1


@pytest.mark.parametrize("title", ["Senior IT Support Specialist", "IT Support Manager", "Accountant"])
def test_wrong_titles_are_dropped(title):
    assert match(replace(JOB, title=title), ["it support"], PREFERENCES, NOW) is None


def test_preferred_shift_raises_the_score_but_never_past_100():
    mine = PREFERENCES | {"prefer_titles": ["overnight"], "prefer_requirements": ["night shift"]}
    plain = match(replace(JOB, description="Overnight shipping"), ["it support"], mine, NOW).score
    assert match(replace(JOB, description="This is a night shift"), ["it support"], mine, NOW).score == plain + 15
    best = replace(JOB, title="Junior IT Support, Overnight", description="1 year of experience. a b c d e")
    top = match(best, ["it support"], mine | {"skills": ["a", "b", "c", "d", "e"]}, NOW)
    assert top.score == 100 == sum(r.points for r in top.reasons)