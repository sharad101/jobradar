"""Download jobs from each job board and convert them to one shared Job shape."""

import html
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote

import httpx

MAX_ATTEMPTS = 3
MAX_WAIT_SECONDS = 60
HIMALAYAS_PAGES = 5  # 20 jobs each, newest first


class SourceError(Exception):
    """A board could not be read. Jobs already saved from it stay as they are."""


@dataclass(frozen=True)
class Job:
    source: str
    board: str
    external_id: str
    title: str
    location: str
    country: str
    workplace: str  # "remote", "hybrid", "onsite" or "" when the board does not say
    url: str
    description: str
    posted_at: str  # ISO 8601, UTC
    company: str = ""  # only when one board lists many companies
    salary: str = ""
    expires_at: str = ""  # only when the board says; ISO 8601, UTC

    @property
    def key(self) -> str:
        return f"{self.source}/{self.external_id}"


def _clean(text: str | None) -> str:
    """Collapse whitespace and drop control characters, which could hijack a terminal."""
    return " ".join("".join(c if c.isprintable() else " " for c in text or "").split())


def _html_to_text(markup: str) -> str:
    return _clean(html.unescape(re.sub(r"<[^>]+>", " ", markup)))


def _utc(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _https(url: str) -> str:
    if not url.startswith("https://"):
        raise ValueError(f"unexpected job link: {url!r}")
    return _clean(url)


def parse_greenhouse(board: str, payload: dict) -> list[Job]:
    jobs = []
    for item in payload["jobs"]:
        location = _clean((item.get("location") or {}).get("name"))
        # Greenhouse has no workplace field; employers write it in the location.
        workplace = next((w for w in ("remote", "hybrid") if w in location.lower()), "")
        jobs.append(Job(
            source="greenhouse",
            board=board,
            external_id=str(item["id"]),
            title=_clean(item["title"]),
            location=location,
            country="",
            workplace=workplace,
            url=_https(item["absolute_url"]),
            # Greenhouse sends HTML that has itself been HTML-escaped.
            description=_html_to_text(html.unescape(item.get("content") or "")),
            posted_at=_utc(datetime.fromisoformat(item.get("first_published") or item["updated_at"])),
        ))
    return jobs


def parse_lever(board: str, payload: list) -> list[Job]:
    jobs = []
    for item in payload:
        categories = item.get("categories") or {}
        places = categories.get("allLocations") or [categories.get("location")]
        workplace = (item.get("workplaceType") or "").replace("on-site", "onsite")
        sections = " ".join(s.get("content") or "" for s in item.get("lists") or [])
        jobs.append(Job(
            source="lever",
            board=board,
            external_id=item["id"],
            title=_clean(item["text"]),
            location=_clean("; ".join(p for p in places if p)),
            country=_clean(item.get("country")),
            workplace="" if workplace == "unspecified" else workplace,
            url=_https(item["hostedUrl"]),
            # Requirements live in "lists", separately from the description.
            description=_clean(f"{item.get('descriptionPlain') or ''} {_html_to_text(sections)}"),
            posted_at=_utc(datetime.fromtimestamp(item["createdAt"] / 1000, UTC)),
        ))
    return jobs


def parse_ashby(board: str, payload: dict) -> list[Job]:
    jobs = []
    for item in payload["jobs"]:
        if item.get("isListed") is False:
            continue
        places = [item.get("location"), *(s.get("location") for s in item.get("secondaryLocations") or [])]
        address = (item.get("address") or {}).get("postalAddress") or {}
        workplace = (item.get("workplaceType") or ("remote" if item.get("isRemote") else "")).lower()
        jobs.append(Job(
            source="ashby",
            board=board,
            external_id=item["id"],
            title=_clean(item["title"]),
            location=_clean("; ".join(p for p in places if p)),
            country=_clean(address.get("addressCountry")),
            workplace=workplace,
            url=_https(item["jobUrl"]),
            description=_clean(item.get("descriptionPlain")),
            posted_at=_utc(datetime.fromisoformat(item["publishedAt"])),
        ))
    return jobs


def _salary(item: dict) -> str:
    low, high = item.get("minSalary"), item.get("maxSalary")
    if not low and not high:
        return ""
    amounts = [f"{n:,.2f}".removesuffix(".00") for n in dict.fromkeys(n for n in (low, high) if n)]
    symbol = "$" if item.get("currency") == "USD" else f"{item.get('currency') or ''} "
    period = {"annual": "year", "hourly": "hour"}.get(item.get("salaryPeriod"), item.get("salaryPeriod"))
    return _clean("–".join(f"{symbol}{a}" for a in amounts) + (f" / {period}" if period else ""))


def parse_himalayas(board: str, payload: dict) -> list[Job]:
    now = time.time()
    return [
        Job(
            source="himalayas",
            board=board,
            external_id=item["guid"],
            title=_clean(item["title"]),
            company=_clean(item["companyName"]),
            location=_clean(", ".join(item.get("locationRestrictions") or ["Worldwide"])),
            country="",
            workplace="remote",
            # Himalayas asks for this link to be used unchanged.
            url=_https(item["applicationLink"]),
            description=_html_to_text(item.get("description") or ""),
            salary=_salary(item),
            posted_at=_utc(datetime.fromtimestamp(item["pubDate"], UTC)),
            expires_at=_utc(datetime.fromtimestamp(item["expiryDate"], UTC)) if item.get("expiryDate") else "",
        )
        for item in payload["jobs"]
        if (item.get("expiryDate") or now) >= now
    ]


SOURCES = {
    "greenhouse": ("https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true", parse_greenhouse),
    "lever": ("https://api.lever.co/v0/postings/{}?mode=json", parse_lever),
    "ashby": ("https://api.ashbyhq.com/posting-api/job-board/{}", parse_ashby),
    # Here a "board" is a search phrase.
    "himalayas": (
        "https://himalayas.app/jobs/api/search?q={}&country=US&seniority=Entry-level&sort=recent&page={page}",
        parse_himalayas,
    ),
}


def _get(client: httpx.Client, url: str) -> httpx.Response:
    """GET with retries for temporary failures, waiting as long as the server asks."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait = 2 ** (attempt - 1)
        try:
            response = client.get(url)
            if response.status_code != 429 and response.status_code < 500:
                return response.raise_for_status()
            error = f"HTTP {response.status_code}"
            retry_after = response.headers.get("Retry-After", "")
            if retry_after.isdigit():
                wait = int(retry_after)
        except httpx.HTTPStatusError as exc:
            raise SourceError(f"HTTP {exc.response.status_code}") from exc
        except httpx.TransportError as exc:
            error = type(exc).__name__
        if attempt == MAX_ATTEMPTS or wait > MAX_WAIT_SECONDS:
            break
        time.sleep(wait)
    raise SourceError(error)


def fetch_board(client: httpx.Client, source: str, board: str) -> list[Job]:
    url, parse = SOURCES[source]
    pages = range(1, HIMALAYAS_PAGES + 1) if source == "himalayas" else [1]
    jobs: dict[str, Job] = {}
    for page in pages:
        response = _get(client, url.format(quote(board, safe=""), page=page))
        try:
            found = parse(board, response.json())
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise SourceError(f"unexpected response format: {exc!r}") from exc
        if not found:
            break
        # Results can shift between pages, so the same job may arrive twice.
        jobs |= {job.external_id: job for job in found}
    return list(jobs.values())
