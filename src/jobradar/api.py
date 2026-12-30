"""Web API for the dashboard: ranked matches, and the jobs the owner is tracking."""

import secrets
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.security import HTTPBasic
from pydantic import BaseModel, HttpUrl, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from jobradar import db
from jobradar.apply import Applier, form_url, job_form_url, record_applied, tracked
from jobradar.ranking import rank

Status = Literal["saved", "applied", "interviewing", "offer", "rejected", "hidden"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ReasonOut(BaseModel):
    text: str
    points: int


class MatchOut(BaseModel):
    key: str
    source: str
    title: str
    company: str
    location: str
    workplace: str
    salary: str
    url: str
    posted_at: datetime
    score: int
    reasons: list[ReasonOut]
    profiles: list[str]
    form_url: str | None  # set when JobRadar can fill in the application form


class MatchesOut(BaseModel):
    last_fetched: datetime | None
    profiles: dict[str, str]
    matches: list[MatchOut]


class EventOut(BaseModel):
    status: Status
    at: datetime


class ApplicationOut(BaseModel):
    id: int
    job_key: str | None
    title: str
    company: str
    location: str
    url: str
    status: Status
    notes: str
    events: list[EventOut]
    form_url: str | None


class TrackJob(BaseModel):
    """Track one of the matches."""

    job_key: str
    status: Status


class TrackOther(BaseModel):
    """Track a job found somewhere else, such as LinkedIn or Indeed."""

    title: ShortText
    company: ShortText
    url: HttpUrl
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)] = ""
    status: Status


class ApplicationChange(BaseModel):
    status: Status | None = None
    notes: Annotated[str, StringConstraints(max_length=5000)] | None = None


class ApplyTo(BaseModel):
    url: HttpUrl
    job_key: str | None = None
    resume: str | None = None  # None picks one from the job title


class ApplyOut(BaseModel):
    step: Literal["opening", "ready", "applied", "closed", "failed"]
    title: str
    company: str
    resume: str
    missing: list[str]
    message: str


def create_app(
    config: dict, db_path: str | Path, web_dir: Path, password: str = "", hosts: tuple[str, ...] = (),
    applier: Applier | None = None,
) -> FastAPI:
    app = FastAPI(title="JobRadar")
    if password:
        read_login = HTTPBasic(auto_error=False)

        # Covers every address, including the page itself. The browser asks for the password.
        @app.middleware("http")
        async def require_password(request: Request, call_next):
            try:
                login = await read_login(request)
            except HTTPException:  # a badly formed login
                login = None
            if not login or not secrets.compare_digest(login.password.encode(), password.encode()):
                return Response("Password needed", 401, {"WWW-Authenticate": 'Basic realm="JobRadar"'})
            return await call_next(request)

    # Stops other websites from reaching this server through a fake domain name.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", *hosts])
    profiles = config["profiles"]

    def connection() -> Iterator[sqlite3.Connection]:
        conn = db.connect(db_path)
        try:
            yield conn
        finally:
            conn.close()

    Conn = Annotated[sqlite3.Connection, Depends(connection)]

    def all_applications(conn: sqlite3.Connection) -> list[dict]:
        return [a | {"form_url": form_url(a["url"]) if applier else None} for a in db.applications(conn)]

    def one_application(conn: sqlite3.Connection, application_id: int) -> dict:
        return next(a for a in all_applications(conn) if a["id"] == application_id)

    @app.get("/api/matches")
    def matches(conn: Conn, days: Annotated[int, Query(ge=1, le=365)] = 30) -> MatchesOut:
        now = datetime.now(UTC)
        jobs = db.open_jobs(conn, (now - timedelta(days=days)).isoformat(timespec="seconds"))
        # One job can match several profiles; show it once.
        found: dict[str, MatchOut] = {}
        for name, profile in profiles.items():
            for m in rank(jobs, profile["titles"], config["preferences"], now):
                job = m.job
                if job.key in found:
                    found[job.key].profiles.append(name)
                    continue
                found[job.key] = MatchOut(
                    key=job.key, source=job.source, title=job.title, company=job.company or job.board,
                    location=job.location, workplace=job.workplace, salary=job.salary, url=job.url,
                    posted_at=job.posted_at, score=m.score, profiles=[name],
                    reasons=[ReasonOut(text=r.text, points=r.points) for r in m.reasons],
                    form_url=job_form_url(job) if applier else None,
                )
        return MatchesOut(
            last_fetched=db.last_fetched(conn),
            profiles={name: p.get("label", name) for name, p in profiles.items()},
            matches=sorted(found.values(), key=lambda m: m.score, reverse=True),
        )

    @app.get("/api/applications")
    def list_applications(conn: Conn) -> list[ApplicationOut]:
        return all_applications(conn)

    @app.post("/api/applications")
    def track(body: TrackJob | TrackOther, conn: Conn) -> ApplicationOut:
        if isinstance(body, TrackJob):
            job = db.find_job(conn, body.job_key)
            if not job:
                raise HTTPException(404, "That job is not in the database")
            details = {"job_key": job.key, "title": job.title, "company": job.company or job.board,
                       "location": job.location, "url": job.url}
        else:
            details = {"job_key": None, "title": body.title, "company": body.company,
                       "location": body.location, "url": str(body.url)}
        now = datetime.now(UTC).isoformat()
        return one_application(conn, db.add_application(conn, details, body.status, now))

    @app.patch("/api/applications/{application_id}")
    def change(application_id: int, body: ApplicationChange, conn: Conn) -> ApplicationOut:
        now = datetime.now(UTC).isoformat()
        if not db.update_application(conn, application_id, body.status, body.notes, now):
            raise HTTPException(404, "No such application")
        return one_application(conn, application_id)

    @app.delete("/api/applications/{application_id}", status_code=204)
    def stop_tracking(application_id: int, conn: Conn) -> None:
        if not db.delete_application(conn, application_id):
            raise HTTPException(404, "No such application")

    # Opens Chrome on this computer, so it is only there when `serve` runs privately.
    if applier:
        @app.get("/api/resumes")
        def resume_names() -> list[str]:
            return [r["name"] for r in applier.applicant["resumes"]]

        @app.get("/api/apply")
        def apply_progress() -> ApplyOut | None:
            return applier.state

        @app.post("/api/apply", status_code=202)
        def open_form(body: ApplyTo, conn: Conn) -> None:
            url = form_url(str(body.url))
            if not url:
                raise HTTPException(422, "JobRadar can only fill in Greenhouse and Ashby forms")
            if body.resume and body.resume not in resume_names():
                raise HTTPException(422, "There is no resume with that name")
            before = tracked(conn, url, body.job_key)
            if before and before["status"] not in ("saved", "hidden"):
                raise HTTPException(409, "You already applied to this job")
            if not applier.start(url, body.job_key, body.resume):
                raise HTTPException(409, "Finish or close the form that is already open in Chrome")

        @app.post("/api/apply/confirm", status_code=204)
        def confirm_applied(conn: Conn) -> None:
            """For when JobRadar did not see the confirmation page."""
            if not applier.state or applier.state["step"] != "closed":
                raise HTTPException(409, "No application is waiting for an answer")
            record_applied(conn, applier.state)
            applier.state = None

        @app.delete("/api/apply", status_code=204)
        def dismiss() -> None:
            if applier.state and applier.state["step"] not in ("opening", "ready"):
                applier.state = None

    if web_dir.is_dir():
        app.frontend("/", directory=web_dir)
    return app
