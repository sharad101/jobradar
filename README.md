# JobRadar

JobRadar collects job postings from employers' own public job boards, saves them,
and ranks them against your searches. Every result says why it matched and links
to the employer's posting.

**Status:** early version, runs on your own computer. See [docs/STATUS.md](docs/STATUS.md).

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

To see matches in the terminal instead, use `uv run jobradar list`.

Useful options: `list --profile it-support`, `list --days 7`, `list --limit 30`.
Employers, job titles, locations and experience limits are set in
[config.toml](config.toml).

## How it works

```mermaid
flowchart LR
    A[Greenhouse] --> D[Convert to one Job shape]
    B[Lever] --> D
    C[Ashby] --> D
    D --> E[(SQLite)]
    E --> F[Filter and score]
    F --> G[Terminal list]
    F --> H[FastAPI] --> I[React dashboard]
```

| File | Job |
|---|---|
| `sources.py` | Downloads each board, retries temporary failures, converts jobs to one shape |
| `db.py` | Saves jobs without duplicates and works out which are still open |
| `ranking.py` | Drops jobs that don't fit, scores the rest and explains each score |
| `api.py` | Gives the dashboard its data, at `/api/matches` |
| `cli.py` | The `fetch`, `list` and `serve` commands |
| `web/src/App.tsx` | The dashboard page |

## Design choices

- **Public job-board APIs, not web scraping.** All three platforms publish job
  feeds that need no login, which are steadier than reading web pages.
- **A failed download never closes a job.** A job counts as closed only when its own
  board downloads successfully without it.
- **Polite retries.** It waits as long as the server's `Retry-After` header asks,
  and gives up on that board if the wait is over a minute.
- **Rules before AI.** Matching is free, repeatable and easy to explain. The score
  is a rough guide, not a prediction of getting hired.
- **One server.** FastAPI serves both the data and the built page.
  [The reasoning](docs/adr/0002-fastapi-and-react.md).
- **SQLite.** Nothing to install or run. [The reasoning](docs/adr/0001-python-and-sqlite.md).

## Known limits

- It only sees employers listed in `config.toml`.
- Reading "years of experience" and US locations from text is approximate.
- Greenhouse has no remote field, so remote is read from the location text.
- Salary is not collected yet.

## Tests

```
uv run pytest
```

Tests use made-up postings and never touch the network.
