"""Rule-based matching. Hard rules drop a job; everything else adds or removes points.

The best possible score is 100. Every point comes with a reason the owner can read.
"""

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
ENTRY_LEVEL = re.compile(r"(?i:\b(?:junior|jr|entry[- ]level|associate|trainee|tier 1|level 1|l1)\b)|\bI$")
NUMBER_WORDS = "one two three four five six seven eight nine ten eleven twelve".split()
_NUMBER = rf"\d{{1,2}}|(?<![\w-])(?:{'|'.join(NUMBER_WORDS)})\b"
# Also reads "four years", "two (2) years", "one to three years" and "2-year".
YEARS = re.compile(
    rf"({_NUMBER})\s*(?:\(\d+\+?\)\s*)?(?:\+|(?:-|–|to)\s*(?:{_NUMBER}|{'|'.join(NUMBER_WORDS)})\+?)?"
    r"[\s-]*(?:years?|yrs?)\b.{0,60}?\bexperience", re.I)


@dataclass(frozen=True)
class Reason:
    text: str
    points: int


@dataclass(frozen=True)
class Match:
    job: Job
    score: int
    reasons: list[Reason]


def find_phrase(phrases: list[str], text: str) -> str | None:
    # Not \b, which fails next to symbols such as the brackets in "(P&C) license".
    return next((p for p in phrases if re.search(rf"(?<!\w){re.escape(p)}(?!\w)", text, re.I)), None)


def years_required(description: str) -> int | None:
    # Over 15 is nearly always the company talking about itself.
    found = [n.lower() for n in YEARS.findall(description)]
    years = [int(n) if n.isdigit() else NUMBER_WORDS.index(n) + 1 for n in found]
    return max((n for n in years if n <= 15), default=None)


def location_fit(job: Job, local_places: list[str]) -> str | None:
    """Why the location works, or None if it does not."""
    if place := find_phrase(local_places, job.location):
        return f"In {place}"
    if job.workplace != "remote":
        return None
    if job.country.upper() in ("US", "USA", "UNITED STATES") or OPEN_TO_US.search(job.location):
        return "Remote, open to the US"
    if not job.country and not re.sub(r"(?i)\bremote\b|\W", "", job.location):
        return "Remote, country not stated"
    return None


def match(job: Job, titles: list[str], preferences: dict, now: datetime) -> Match | None:
    phrase = find_phrase(titles, job.title)
    if not phrase or find_phrase(preferences["exclude_titles"] + preferences.get("avoid_titles", []), job.title):
        return None
    location = location_fit(job, preferences["local_places"])
    if not location:
        return None

    reasons = [Reason(f"Title has “{phrase}”", 40)]
    reasons.append(Reason(location, -10 if location.endswith("not stated") else 0))

    days = max((now - datetime.fromisoformat(job.posted_at)).days, 0)
    age = "today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"
    reasons.append(Reason(f"Posted {age}", 20 if days <= 3 else 12 if days <= 7 else 6 if days <= 14 else 0))

    if ENTRY_LEVEL.search(job.title):
        reasons.append(Reason("Entry-level title", 10))

    years = years_required(job.description)
    if years is None:
        reasons.append(Reason("Experience not stated", 0))
    else:
        fits = years <= preferences["max_years_experience"]
        reasons.append(Reason(f"Asks for {years} year{'' if years == 1 else 's'} of experience", 10 if fits else -30))

    # Only the start has to match, so "ticket" also finds "tickets" and "ticketing".
    skills = [s for s in preferences.get("skills", []) if re.search(rf"\b{re.escape(s)}", job.description, re.I)]
    if skills:
        reasons.append(Reason(f"Uses your skills: {', '.join(skills)}", min(len(skills) * 4, 20)))
    if gap := find_phrase(preferences.get("avoid_requirements", []), job.description):
        reasons.append(Reason(f"Mentions “{gap}”", -40))
    wanted = find_phrase(preferences.get("prefer_titles", []), job.title) or find_phrase(
        preferences.get("prefer_requirements", []), job.description)
    score = sum(r.points for r in reasons)
    if wanted:
        bonus = min(15, 100 - score)  # keeps the best score at 100
        reasons.append(Reason(f"You prefer “{wanted}”", bonus))
        score += bonus
    return Match(job, max(score, 0), reasons)


def rank(jobs: list[Job], titles: list[str], preferences: dict, now: datetime) -> list[Match]:
    """Every job that fits, best first."""
    found = [m for job in jobs if (m := match(job, titles, preferences, now))]
    return sorted(found, key=lambda m: m.score, reverse=True)
