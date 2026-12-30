"""Make data/demo.db, full of invented jobs, to try or photograph the dashboard.

uv run python scripts/demo.py
uv run jobradar --db data/demo.db --about-me about-me.example.toml serve
"""

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

from jobradar import db
from jobradar.sources import Job

TITLES = [
    "Help Desk Technician", "IT Support Specialist", "Service Desk Analyst I", "Technical Support Agent",
    "Desktop Support Technician", "Junior IT Support Specialist", "Tier 1 Help Desk Associate",
    "Customer Support Representative", "Customer Service Representative", "Customer Support Agent",
    "Live Chat Support Specialist", "Member Support Specialist", "Customer Experience Associate",
    "Client Support Specialist", "Contact Center Representative I", "Technical Customer Support Specialist",
]
COMPANIES = [
    "Northwind Health", "Bluebird Travel", "Fernway Software", "Copperline Bank", "Lumen & Oak",
    "Harbor Learning", "Pinecrest Foods", "Quillstack", "Tidewater Energy", "Mosaic Mobile",
]
DETAILS = [
    "Answer tickets and troubleshoot Windows laptops.", "Great customer service over chat and email.",
    "1 year of experience in support.", "2+ years of experience required.", "5 years of experience required.",
    "Use SQL to look up accounts.", "Keep ticket notes up to date.",
]
TRACKED = ["saved", "saved", "saved", "applied", "applied", "interviewing", "offer", "rejected"]


def main() -> None:
    random.seed(7)
    now = datetime.now(UTC)
    path = Path("data/demo.db")
    path.unlink(missing_ok=True)
    jobs = []
    for i in range(48):
        pay = random.randrange(18, 30)
        jobs.append(Job(
            source="demo", board="demo", external_id=str(i), title=TITLES[i % len(TITLES)],
            company=random.choice(COMPANIES), location="United States", country="US", workplace="remote",
            url="https://example.com/job", description=" ".join(random.sample(DETAILS, random.randint(1, 5))),
            salary=f"${pay}–${pay + 6} / hour" if random.random() < 0.7 else "",
            posted_at=(now - timedelta(days=random.randrange(0, 22))).isoformat(timespec="seconds"),
        ))
    conn = db.connect(path)
    db.save_board(conn, "demo", "demo", jobs, now.isoformat())
    for i, status in enumerate(TRACKED):
        job = jobs[i * 5]
        details = {"job_key": job.key, "title": job.title, "company": job.company,
                   "location": job.location, "url": job.url}
        started = now - timedelta(days=12 - i)
        application = db.add_application(conn, details, "saved", started.isoformat())
        path_to_status = {"saved": [], "applied": ["applied"], "rejected": ["applied", "rejected"],
                          "interviewing": ["applied", "interviewing"], "offer": ["applied", "interviewing", "offer"]}
        for step, reached in enumerate(path_to_status[status], 1):
            db.update_application(conn, application, reached, None, (started + timedelta(days=step)).isoformat())
        if status == "interviewing":
            db.update_application(conn, application, None, "Video call with the support lead. Ask about shifts.", "")
    conn.close()
    print(f"Made {path} with {len(jobs)} invented jobs")


if __name__ == "__main__":
    main()
