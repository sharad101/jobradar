import argparse
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import uvicorn

from jobradar import db
from jobradar.api import create_app
from jobradar.ranking import rank
from jobradar.sources import SOURCES, SourceError, fetch_board


def fetch(config: dict, conn, workers: int) -> int:
    boards = [(source, board) for source, names in config["sources"].items() for board in names]
    if unknown := set(config["sources"]) - set(SOURCES):
        sys.exit(f"Unknown source in config: {', '.join(sorted(unknown))}")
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


def serve(config: dict, db_path: str, port: int) -> int:
    web_dir = Path("web/dist")
    if not web_dir.is_dir():
        print("The page is not built yet. In the web folder, run: npm install, then npm run build", file=sys.stderr)
        return 1
    print(f"Dashboard: http://localhost:{port}  (press Ctrl+C to stop)")
    # Only this computer can connect.
    uvicorn.run(create_app(config, db_path, web_dir), host="127.0.0.1", port=port, log_level="warning")
    return 0


def main() -> int:
    # Older Windows consoles cannot print every character in a job title.
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(prog="jobradar", description="Find jobs from employer job boards.")
    parser.add_argument("--config", default="config.toml")
    parser.add_argument("--about-me", default="private/about-me.toml", help="your skills and dealbreakers")
    parser.add_argument("--db", default="data/jobradar.db")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch_cmd = commands.add_parser("fetch", help="download current jobs")
    fetch_cmd.add_argument("--workers", type=int, default=4, help="boards to download at once")
    list_cmd = commands.add_parser("list", help="show your best matches")
    list_cmd.add_argument("--profile")
    list_cmd.add_argument("--days", type=int, default=30, help="ignore jobs posted before this")
    list_cmd.add_argument("--limit", type=int, default=15)
    serve_cmd = commands.add_parser("serve", help="open the dashboard")
    serve_cmd.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    try:
        config = tomllib.loads(Path(args.config).read_text(encoding="utf-8"))
        about_me = Path(args.about_me)
        if about_me.is_file():
            config["preferences"] |= tomllib.loads(about_me.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        parser.error(f"cannot read settings: {exc}")

    if args.command == "serve":
        return serve(config, args.db, args.port)

    conn = db.connect(args.db)
    try:
        if args.command == "fetch":
            return fetch(config, conn, args.workers)
        if args.profile and args.profile not in config["profiles"]:
            parser.error(f"unknown profile; choose from {', '.join(config['profiles'])}")
        return show(config, conn, args.profile, args.days, args.limit)
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
