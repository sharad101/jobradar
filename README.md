# JobRadar

JobRadar collects job postings from public job feeds, ranks them against your
experience, fills in application forms for you to check and submit, and tracks the
ones you apply to. Every score says how it was reached.

![The dashboard: a radar where each dot is a job, beside a ranked list](docs/images/dashboard.png)

<details>
<summary>The applications board</summary>

![Applications sorted into saved, applied, interviewing, offer and rejected](docs/images/applications.png)

</details>

The jobs pictured are invented.

**Status:** runs on your own computer. See [docs/STATUS.md](docs/STATUS.md).

## Try it

You need [uv](https://docs.astral.sh/uv/) for Python and [Node.js](https://nodejs.org/)
for the web page. Build the page once:

```
cd web
npm install
npm run build
cd ..
```

Then download jobs and open the dashboard at http://localhost:8000:

```
uv run jobradar fetch
uv run jobradar serve
```

To rank jobs by your own skills, copy `about-me.example.toml` to `private/about-me.toml`
and edit it. Git ignores that folder.

To have application forms filled in, copy `applicant.example.toml` to
`private/applicant.toml`, edit it and restart. You need Google Chrome. Matches from Greenhouse
and Ashby then get an **Apply** button, and **Apply by link** takes any other job on those two
sites. List one resume for each kind of job, and Apply attaches the one that fits the job title, or
the one you pick. JobRadar never submits a form: you check it and click Submit.

To look around with invented jobs instead of real ones:

```
uv run python scripts/demo.py
uv run jobradar --db data/demo.db --about-me about-me.example.toml serve
```

To see matches in the terminal instead, use `uv run jobradar list`.

Useful options: `list --profile it-support`, `list --days 7`, `list --limit 30`.
Employers, searches, job titles, locations and experience limits are set in
[config.toml](config.toml).

## How it works

```mermaid
flowchart LR
    A[Greenhouse] --> D[Convert to one Job shape]
    B[Lever] --> D
    C[Ashby] --> D
    J[Himalayas, off by default] -.-> D
    D --> E[(SQLite)]
    E --> F[Filter and score]
    F --> G[Terminal list]
    F --> H[FastAPI] <--> I[React dashboard]
    H <-->|applications| E
```

| File | Job |
|---|---|
| `sources.py` | Downloads each board, retries temporary failures, converts jobs to one shape |
| `db.py` | Saves jobs without duplicates, works out which are still open, and stores your applications |
| `ranking.py` | Drops jobs that don't fit, scores the rest and explains each score |
| `apply.py` | Fills in application forms in Chrome and notices when one is sent |
| `api.py` | The web API: `/api/matches`, `/api/applications` and `/api/apply` |
| `cli.py` | The `fetch`, `list` and `serve` commands |
| `web/src/hooks/` | React hooks for saving changes, autosaving notes and keeping filters in the address |
| `web/src/components/` | The radar, job list, applications board and job panel |

## Design choices

- **Public job-board APIs, not web scraping.** All four sources publish job
  feeds that need no login, which are steadier than reading web pages.
- **A failed download never closes a job.** A job counts as closed only when its own
  board downloads successfully without it.
- **Polite retries.** It waits as long as the server's `Retry-After` header asks,
  and gives up on that board if the wait is over a minute.
- **Rules before AI.** Matching is free, repeatable and easy to explain. The score
  is a rough guide, not a prediction of getting hired.
- **Changes show at once.** Moving a job updates the page first, then saves. If saving
  fails, the page goes back. [The reasoning](docs/adr/0003-dashboard-libraries.md).
- **Applications keep their own copy** of the job's details, so they survive the posting
  being taken down.
- **You press Submit.** Questions it is unsure about are left for you.
  [The reasoning](docs/adr/0005-filling-in-applications.md).
- **One server.** FastAPI serves both the data and the built page.
  [The reasoning](docs/adr/0002-fastapi-and-react.md).
- **One password online.** It guards every page, and the server will not start publicly
  without one. [The reasoning](docs/adr/0004-hosting.md).
- **SQLite.** Nothing to install or run. [The reasoning](docs/adr/0001-python-and-sqlite.md).

## Known limits

- It only sees the employers and searches listed in `config.toml`.
- Listings are not checked for scams. Look a company up before sharing personal details.
- Reading "years of experience" and US locations from text is approximate.
- Greenhouse has no remote field, so remote is read from the location text.
- Forms can be filled in only on Greenhouse and Ashby.
- Salary is shown only for jobs from Himalayas, which is turned off in `config.toml`.

## Tests

```
uv run pytest
cd web
npm test
```

Tests use made-up postings and forms and never touch the network. The form tests need
Google Chrome and are skipped without it.
