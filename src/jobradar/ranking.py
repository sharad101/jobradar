"""Rule-based matching. Hard rules drop a job; preferences only move its score."""

import re
from dataclasses import dataclass
from datetime import datetime

from jobradar.sources import Job

STATES = (
    "Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|"
    "Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|"
    "Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|"
    "New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|"
    "South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|"
    "Wisconsin|Wyoming"
)
# shortcut: skips CO, DE, ID, IL and IN, which are also country codes; use a geocoder if real jobs get missed.
STATE_CODES = (
    "AL|AK|AZ|AR|CA|CT|DC|FL|GA|HI|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|"
    "OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY"
)
OPEN_TO_US = re.compile(
    rf"\b(?:US|USA|AMER|{STATE_CODES})\b|\bU\.S\.|"
    rf"(?i:\b(?:United States|North America|Americas|Global|Worldwide|Anywhere|{STATES})\b)"
)
ENTRY_LEVEL = re.compile(r"(?i:\b(?:junior|jr|entry[- ]level|associate|tier 1|level 1)\b)|\bI$")
YEARS = re.compile(r"(\d{1,2})\s*(?:\+|(?:-|–|to)\s*\d{1,2}\+?)?\s*(?:years?|yrs?)\b.{0,60}?\bexperience", re.I)


@dataclass(frozen=True)
class Match:
    job: Job
    score: int
    reasons: list[str]


def _find(phrases: list[str], text: str) -> str | None:
    return next((p for p in phrases if re.search(rf"\b{re.escape(p)}\b", text, re.I)), None)


def years_required(description: str) -> int | None:
    # Over 15 is nearly always the company talking about itself.
    years = [n for n in map(int, YEARS.findall(description)) if n <= 15]
    return max(years, default=None)


def location_fit(job: Job, local_places: list[str]) -> str | None:
    """Why the location works, or None if it does not."""
    if place := _find(local_places, job.location):
        return f"in {place}"
    if job.workplace != "remote":
        return None
    if job.country.upper() in ("US", "USA", "UNITED STATES") or OPEN_TO_US.search(job.location):
        return "remote, open to US"
    if not job.country and not re.sub(r"(?i)\bremote\b|\W", "", job.location):
        return "remote, country not stated"
    return None


def match(job: Job, titles: list[str], preferences: dict, now: datetime) -> Match | None:
    phrase = _find(titles, job.title)
    if not phrase or _find(preferences["exclude_titles"], job.title):
        return None
    location = location_fit(job, preferences["local_places"])
    if not location:
        return None

    score, reasons = 50, [f'title has "{phrase}"', location]
    if location.endswith("not stated"):
        score -= 10

    days = (now - datetime.fromisoformat(job.posted_at)).days
    score += 25 if days <= 3 else 15 if days <= 7 else 8 if days <= 14 else 0
    reasons.append(f"posted {days}d ago")

    if ENTRY_LEVEL.search(job.title):
        score += 10
        reasons.append("entry-level title")

    years = years_required(job.description)
    if years is None:
        reasons.append("experience not stated")
    else:
        score += 15 if years <= preferences["max_years_experience"] else -30
        reasons.append(f"asks for {years}y experience")
    return Match(job, score, reasons)


def rank(jobs: list[Job], titles: list[str], preferences: dict, now: datetime) -> list[Match]:
    """Every job that fits, best first."""
    found = [m for job in jobs if (m := match(job, titles, preferences, now))]
    return sorted(found, key=lambda m: m.score, reverse=True)
