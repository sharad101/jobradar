# Code map

Read this before searching the code. Update it when a file's job changes.

## How data flows

- Download: `cli.fetch` → `sources.fetch_board` → `db.save_board`
- Show matches: `web/` → `api.matches` → `db.open_jobs` → `ranking.rank`
- Track a job: `web/` → `api.track` or `api.change` → `db`
- Apply: `web/` → `api.open_form` → `apply.Applier` → Chrome → `apply.record_applied` → `db`

## Python, in `src/jobradar/`

| File | Its job | Start at |
|---|---|---|
| `sources.py` | Downloads boards and turns each format into one `Job` | `Job`, `fetch_board`, `parse_*` |
| `db.py` | The only file with SQL. Decides which jobs are open | `save_board`, `open_jobs`, `keep_only` |
| `ranking.py` | Drops jobs that do not fit, scores the rest with reasons | `match`, `rank`, `find_phrase` |
| `api.py` | Web addresses and input checks | `create_app` |
| `apply.py` | Picks a resume and fills in Greenhouse and Ashby forms. Never submits | `choose_resume`, `answer_for`, `fill_form`, `Applier` |
| `cli.py` | The commands `fetch`, `list` and `serve`; reads the settings | `main`, `read_applicant` |

## Page, in `web/src/`

- `app.tsx`: the frame and the open job. `lib/api.ts`: types and every server call.
- `hooks/`: `use-applications` (tracking), `use-apply` (forms), `use-autosave`, `use-url-param`.
- `components/`: `matches-view`, `match-card`, `radar`, `applications-view`, `job-sheet`,
  `add-job-dialog`, `apply` (link box, resume picker, progress).
- `components/ui/`: copied from shadcn/ui. Rarely needs reading.

## To change something

| Change | Files |
|---|---|
| Employers, job titles, places | `config.toml` |
| Skills and dealbreakers | `private/about-me.toml` |
| Form answers, resumes and which jobs each fits | `private/applicant.toml` |
| A field on a job | `sources.py`, `db.py`, `MatchOut` in `api.py`, `lib/api.ts`, `scripts/demo.py` |
| A question Apply can answer | `answer_for` in `apply.py`, `tests/test_apply.py` |
| Another site Apply can fill in | `FORM_LINKS`, `RESUME`, `SCAN` and `submitted` in `apply.py` |

## Not obvious from the code

- HiringCafe is not in the app. It is used through its MCP server in chat.
- `serve` uses the built page: run `npm run build` in `web/` after changing it.
- On Windows, stop `serve` before `uv run`, or the program file is locked.
- Apply is off when a password is set, because Chrome opens on the server's computer.
- Reasons for the big choices are in `docs/adr/`.
