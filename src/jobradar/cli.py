import argparse
import os
import sys
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import uvicorn

from jobradar import db
from jobradar.api import create_app
from jobradar.apply import Applier
from jobradar.ranking import rank
from jobradar.sources import SOURCES, SourceError, fetch_board


def all_boards(config: dict) -> list[tuple[str, str]]:
    return [(source, board) for source, names in config["sources"].items() for board in names]


def fetch(boards: list[tuple[str, str]], conn, workers: int) -> int:
    now = datetime.now(UTC).isoformat()
    started = time.perf_counter()
    total = new = failed = 0

    with httpx.Client(timeout=30, headers={"User-Agent": "jobradar/0.1"}) as client:

        def download(target):
            try:
                return target, fetch_board(client, *target), None
            except SourceError as exc:
                return target, [], exc

        # Downloads overlap; database writes stay on this thread.
        with ThreadPoolExecutor(workers) as pool:
            for (source, board), jobs, error in pool.map(download, boards):
                if error:
                    failed += 1
                    print(f"FAILED {source}/{board}: {error}", file=sys.stderr)
                    continue
                added = db.save_board(conn, source, board, jobs, now)
                total, new = total + len(jobs), new + added
                print(f"{source}/{board}: {len(jobs)} jobs, {added} new")

    print(f"\n{total} jobs ({new} new) from {len(boards) - failed} of {len(boards)} boards "
          f"in {time.perf_counter() - started:.1f}s")
    return 1 if failed else 0


def show(config: dict, conn, profile: str | None, days: int, limit: int) -> int:
    now = datetime.now(UTC)
    jobs = db.open_jobs(conn, (now - timedelta(days=days)).isoformat(timespec="seconds"))
    for name in [profile] if profile else config["profiles"]:
        titles = config["profiles"][name]["titles"]
        found = rank(jobs, titles, config["preferences"], now)
        print(f"\n== {name}: {len(found)} matches, showing {min(limit, len(found))} ==")
        for m in found[:limit]:
            print(f"\n[{m.score}] {m.job.title} | {m.job.company or m.job.board} | "
                  f"{m.job.location or 'location not stated'}{' | ' + m.job.salary if m.job.salary else ''}")
            print(f"     {'; '.join(f'{r.text} ({r.points:+})' if r.points else r.text for r in m.reasons)}")
            print(f"     {m.job.url}")
    return 0


def fetch_due(config: dict, db_path: str, hours: int) -> None:
    """Download only the boards whose last success is older than this, so a failed one is retried."""
    conn = db.connect(db_path)
    try:
        db.keep_only(conn, all_boards(config))
        times = db.board_times(conn)
        cutoff = datetime.now(UTC) - timedelta(hours=hours)
        due = [b for b in all_boards(config) if b not in times or datetime.fromisoformat(times[b]) < cutoff]
        if due:
            fetch(due, conn, workers=4)
    finally:
        conn.close()


def keep_fresh(config: dict, db_path: str, hours: int) -> None:
    """Check once an hour for boards to download."""
    while True:
        try:
            fetch_due(config, db_path, hours)
        except Exception as exc:  # one bad download must not stop the next one
            print(f"Download failed: {exc!r}", file=sys.stderr)
        time.sleep(3600)


def read_applicant(path: Path) -> dict:
    """The owner's answers for application forms."""
    applicant = tomllib.loads(path.read_text(encoding="utf-8"))
    if absent := {"first_name", "last_name", "email", "phone", "resumes"} - set(applicant):
        raise ValueError(f"{path} needs {', '.join(sorted(absent))}")
    if not applicant["resumes"]:
        raise ValueError(f"{path} needs at least one resume")
    for resume in applicant["resumes"]:
        if absent := {"name", "file"} - set(resume):
            raise ValueError(f"a resume in {path} needs {', '.join(sorted(absent))}")
        if not Path(resume["file"]).is_file():
            raise ValueError(f"no resume at {resume['file']}")
    return applicant


def serve(config: dict, db_path: str, host: str, port: int, fetch_hours: int, applier: Applier | None = None) -> int:
    web_dir = Path("web/dist")
    if not web_dir.is_dir():
        print("The page is not built yet. In the web folder, run: npm install, then npm run build", file=sys.stderr)
        return 1
    password = os.environ.get("JOBRADAR_PASSWORD", "")
    hosts = tuple(os.environ.get("JOBRADAR_HOSTS", "").split())
    # Nothing slows down guessing, so the password has to be long.
    if host != "127.0.0.1" and len(password) < 20:
        print("To accept other computers, set JOBRADAR_PASSWORD to at least 20 characters.", file=sys.stderr)
        return 1
    if fetch_hours:
        threading.Thread(target=keep_fresh, args=(config, db_path, fetch_hours), daemon=True).start()
    print(f"Dashboard: http://localhost:{port}  (press Ctrl+C to stop)", flush=True)
    # Chrome opens on this computer, so a public server cannot offer it.
    app = create_app(config, db_path, web_dir, password, hosts, None if password else applier)
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


def main() -> int:
    # Older Windows consoles cannot print every character in a job title.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="jobradar", description="Find jobs from employer job boards.")
    parser.add_argument("--config", default="config.toml")
    parser.add_argument("--about-me", default="private/about-me.toml", help="your skills and dealbreakers")
    parser.add_argument("--db", default="data/jobradar.db")
    parser.add_argument("--applicant", default="private/applicant.toml", help="your answers for application forms")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch_cmd = commands.add_parser("fetch", help="download current jobs")
    fetch_cmd.add_argument("--workers", type=int, default=4, help="boards to download at once")
    list_cmd = commands.add_parser("list", help="show your best matches")
    list_cmd.add_argument("--profile")
    list_cmd.add_argument("--days", type=int, default=30, help="ignore jobs posted before this")
    list_cmd.add_argument("--limit", type=int, default=15)
    serve_cmd = commands.add_parser("serve", help="open the dashboard")
    serve_cmd.add_argument("--port", type=int, default=8000)
    serve_cmd.add_argument("--host", default="127.0.0.1", help="0.0.0.0 lets other computers connect")
    serve_cmd.add_argument("--fetch-hours", type=int, default=0, help="also download jobs this often")
    args = parser.parse_args()

    applier = None
    try:
        config = tomllib.loads(Path(args.config).read_text(encoding="utf-8"))
        about_me = Path(args.about_me)
        if about_me.is_file():
            config["preferences"] |= tomllib.loads(about_me.read_text(encoding="utf-8"))
        applicant = Path(args.applicant)
        if args.command == "serve" and applicant.is_file():
            applier = Applier(read_applicant(applicant), args.db, applicant.with_name("answers.json"))
    except (OSError, ValueError) as exc:
        parser.error(f"cannot read settings: {exc}")
    if unknown := set(config["sources"]) - set(SOURCES):
        parser.error(f"unknown source in {args.config}: {', '.join(sorted(unknown))}")

    if args.command == "serve":
        return serve(config, args.db, args.host, args.port, args.fetch_hours, applier)

    conn = db.connect(args.db)
    try:
        if args.command == "fetch":
            db.keep_only(conn, all_boards(config))
            return fetch(all_boards(config), conn, args.workers)
        if args.profile and args.profile not in config["profiles"]:
            parser.error(f"unknown profile; choose from {', '.join(config['profiles'])}")
        return show(config, conn, args.profile, args.days, args.limit)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
