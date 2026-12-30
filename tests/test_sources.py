"""All payloads here are made up; no real postings are copied into the repo."""

import httpx
import pytest

from jobradar import sources
from jobradar.sources import SourceError, fetch_board

GREENHOUSE = {"jobs": [{
    "id": 101,
    "title": "Help Desk\x1b[31m Technician",
    "location": {"name": "Remote - US"},
    "absolute_url": "https://example.com/gh/101",
    "content": "&lt;p&gt;Needs 1+ years of experience &amp;amp; patience&lt;/p&gt;",
    "first_published": "2026-01-01T20:00:00-05:00",
    "updated_at": "2026-01-05T00:00:00-05:00",
}]}
LEVER = [{
    "id": "abc",
    "text": "Customer Support Agent",
    "country": "US",
    "workplaceType": "on-site",
    "createdAt": 1767225600000,
    "hostedUrl": "https://example.com/lever/abc",
    "categories": {"location": "Newark, NJ", "allLocations": ["Newark, NJ", "Austin, TX"]},
    "descriptionPlain": "Help customers.",
    "lists": [{"text": "Requirements", "content": "<li>2 years experience</li>"}],
}]
ASHBY = {"jobs": [
    {
        "id": "x1",
        "title": "IT Support Specialist",
        "location": "Remote",
        "secondaryLocations": [{"location": "Philadelphia"}],
        "publishedAt": "2026-01-02T12:00:00.000+00:00",
        "isListed": True,
        "isRemote": True,
        "workplaceType": None,
        "address": {"postalAddress": {"addressCountry": "United States"}},
        "jobUrl": "https://example.com/ashby/x1",
        "descriptionPlain": "Fix laptops.",
    },
    {"id": "x2", "isListed": False},
]}


HIMALAYAS = {"jobs": [
    {
        "guid": "https://example.com/h/1",
        "title": "Help Desk Specialist",
        "companyName": "Acme",
        "locationRestrictions": ["United States"],
        "applicationLink": "https://example.com/h/1?utm_source=api",
        "description": "<p>Answer tickets</p>",
        "minSalary": 18.5, "maxSalary": 24, "salaryPeriod": "hourly", "currency": "USD",
        "pubDate": 1767225600, "expiryDate": 4102444800,
    },
]}
EXPIRED = {"jobs": [HIMALAYAS["jobs"][0] | {"guid": "old", "expiryDate": 1}]}


def client(*responses):
    """A client that returns these responses in order, then fails the test if called again."""
    queue = iter(responses)
    return httpx.Client(transport=httpx.MockTransport(lambda request: next(queue)))


@pytest.fixture
def sleeps(monkeypatch):
    calls = []
    monkeypatch.setattr(sources.time, "sleep", calls.append)
    return calls


def test_greenhouse():
    [job] = fetch_board(client(httpx.Response(200, json=GREENHOUSE)), "greenhouse", "acme")
    assert job.title == "Help Desk [31m Technician"  # escape character removed
    assert job.workplace == "remote"
    assert job.description == "Needs 1+ years of experience & patience"
    assert job.posted_at == "2026-01-02T01:00:00+00:00"


def test_lever():
    [job] = fetch_board(client(httpx.Response(200, json=LEVER)), "lever", "acme")
    assert job.workplace == "onsite"
    assert job.location == "Newark, NJ; Austin, TX"
    assert job.description == "Help customers. 2 years experience"
    assert job.posted_at == "2026-01-01T00:00:00+00:00"


def test_ashby_skips_unlisted_jobs():
    [job] = fetch_board(client(httpx.Response(200, json=ASHBY)), "ashby", "acme")
    assert (job.workplace, job.country) == ("remote", "United States")
    assert job.location == "Remote; Philadelphia"


def test_himalayas_reads_pages_until_one_is_empty():
    responses = client(httpx.Response(200, json=HIMALAYAS), httpx.Response(200, json=HIMALAYAS),
                       httpx.Response(200, json=EXPIRED))
    [job] = fetch_board(responses, "himalayas", "help desk")
    assert (job.company, job.salary) == ("Acme", "$18.50–$24 / hour")
    assert job.expires_at == "2100-01-01T00:00:00+00:00"
    assert job.key == "himalayas/https://example.com/h/1"
    assert job.url.endswith("?utm_source=api")


def test_retry_waits_as_long_as_the_server_asks(sleeps):
    responses = client(httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(503),
                       httpx.Response(200, json=LEVER))
    assert len(fetch_board(responses, "lever", "acme")) == 1
    assert sleeps == [7, 2]


def test_gives_up_when_asked_to_wait_too_long(sleeps):
    with pytest.raises(SourceError, match="429"):
        fetch_board(client(httpx.Response(429, headers={"Retry-After": "3600"})), "lever", "acme")
    assert sleeps == []


def test_missing_board_is_not_retried(sleeps):
    with pytest.raises(SourceError, match="404"):
        fetch_board(client(httpx.Response(404)), "ashby", "nope")
    assert sleeps == []


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="<html>maintenance</html>"),
    httpx.Response(200, json={"jobs": [{"id": 1}]}),
    httpx.Response(200, json={"jobs": [GREENHOUSE["jobs"][0] | {"absolute_url": "javascript:alert(1)"}]}),
])
def test_bad_responses_are_reported(response):
    with pytest.raises(SourceError, match="unexpected response format"):
        fetch_board(client(response), "greenhouse", "acme")
