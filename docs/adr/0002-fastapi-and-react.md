# 2. FastAPI serves a React page

Date: 2026-12-29. Status: accepted.

## Context

Matches need to be easy to browse and filter. Application tracking comes next, so
the page will soon need to save changes as well as show data.

## Options

- **HTML pages made by Python.** Least code, but every filter reloads the page.
- **Separate frontend and backend servers.** Common for large teams, but means two
  things to run and browser cross-origin (CORS) rules to configure.
- **React page built to plain files, served by FastAPI.** One command and one address.

## Decision

React with TypeScript, built by Vite and served by FastAPI. The dashboard and the
`list` command call the same ranking code, so they always agree.

The server chooses jobs by date and scores them. The browser then does the search,
role and remote filters, because the result is a short list and this feels instant.

## Consequences

- Node.js is needed to build the page, but not to run it.
- The page must be rebuilt after its code changes.
- The server accepts connections only from this computer and has no login. Hosting
  it online would need one.
- Scores are recalculated on each request. If that gets slow, store them in the database.
