"""Web API for the dashboard. It only reads what `jobradar fetch` has saved."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel

from jobradar import db
from jobradar.ranking import rank


class MatchOut(BaseModel):
    id: str
    title: str
    company: str
    location: str
    workplace: str
    url: str
    posted_at: datetime
    score: int
    reasons: list[str]
    profiles: list[str]


class MatchesOut(BaseModel):
    last_fetched: datetime | None
    profiles: dict[str, str]
    matches: list[MatchOut]


def create_app(config: dict, db_path: str | Path, web_dir: Path) -> FastAPI:
    app = FastAPI(title="JobRadar")
    profiles = config["profiles"]

    @app.get("/api/matches")
    def matches(days: Annotated[int, Query(ge=1, le=365)] = 30) -> MatchesOut:
        now = datetime.now(UTC)
        conn = db.connect(db_path)
        try:
            jobs = db.open_jobs(conn, (now - timedelta(days=days)).isoformat(timespec="seconds"))
            last_fetched = db.last_fetched(conn)
        finally:
            conn.close()

        # One job can match several profiles; show it once.
        found: dict[str, MatchOut] = {}
        for name, profile in profiles.items():
            for m in rank(jobs, profile["titles"], config["preferences"], now):
                job = m.job
                key = f"{job.source}/{job.board}/{job.external_id}"
                if key in found:
                    found[key].profiles.append(name)
                    continue
                found[key] = MatchOut(
                    id=key, title=job.title, company=job.board, location=job.location,
                    workplace=job.workplace, url=job.url, posted_at=job.posted_at,
                    score=m.score, reasons=m.reasons, profiles=[name],
                )
        return MatchesOut(
            last_fetched=last_fetched,
            profiles={name: p.get("label", name) for name, p in profiles.items()},
            matches=sorted(found.values(), key=lambda m: m.score, reverse=True),
        )

    if web_dir.is_dir():
        app.frontend("/", directory=web_dir)
    return app
