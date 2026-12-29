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
    db.save_board(conn, "lever", "other", [replace(JOB, board="other")], "t2")
    assert {j.board for j in db.open_jobs(conn, "2026-01-01")} == {"acme", "other"}
    db.save_board(conn, "lever", "acme", [], "t3")
    assert {j.board for j in db.open_jobs(conn, "2026-01-01")} == {"other"}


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
    ("Our 30 years of industry experience", None),
    ("Benefits after 1 year", None),
])
def test_years_required(text, years):
    assert years_required(text) == years


def test_match_scores_and_explains():
    result = match(JOB, ["it support"], PREFERENCES, NOW)
    assert result.score == 90
    assert result.reasons == ['title has "it support"', "remote, open to US", "posted 2d ago",
                              "asks for 1y experience"]
    too_senior = match(replace(JOB, description="8 years experience"), ["it support"], PREFERENCES, NOW)
    assert too_senior.score == 45


@pytest.mark.parametrize("title", ["Senior IT Support Specialist", "IT Support Manager", "Accountant"])
def test_wrong_titles_are_dropped(title):
    assert match(replace(JOB, title=title), ["it support"], PREFERENCES, NOW) is None
