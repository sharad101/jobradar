# 4. One private copy online, behind a password

Date: 2026-12-29. Status: accepted, but no host is chosen yet. It has to be free.

## Context

The dashboard should work from any device. It holds private notes and applications.

## Decision

- **One container with one small disk.** SQLite is a file, so it needs a disk that
  survives restarts. One person uses this, so one server is enough.
- **One password for everything**, checked before any page or data is sent, using the
  browser's built-in login (HTTP Basic). There are no user accounts to build or leak.
- **The server downloads jobs itself**, in a background thread. Each board is downloaded once a
  day, and one that failed is tried again an hour later. A separate
  scheduler would be one more thing to run.

## Consequences

- The server refuses to accept other computers without a password of 20 or more
  characters, because nothing slows down guessing.
- The login is only safe over HTTPS, so the host has to provide it.
- There is no sign-out button; closing the browser usually signs out.
- If other people ever need accounts, this has to be replaced with a real login system.
