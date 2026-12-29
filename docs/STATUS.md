# Status

Updated 2026-12-29.

## Working

- Fetching from Greenhouse, Lever and Ashby. Last real run: 8,760 jobs, 36 of 36 boards.
- Saving to SQLite without duplicates, and tracking which jobs are still open.
- Filtering and scoring for two searches: IT support and customer service.
- Dashboard with search, role, date and remote filters. Checked by hand in a
  browser at desktop and phone sizes; only the API has automated tests.

## Learned

- Entry-level support jobs are rare on these platforms: 8 matches in 8,760 jobs.
  Of 157 other live boards checked, only 4 had a match.
- Speed: 1 download at a time and 4 at a time both took between 9 and 43 seconds.
  The network varied too much to say which is faster.

## Open decisions

- Whether to include on-site and hybrid jobs in New York City.

## Decided

- Target roles for now: remote customer service and basic IT support. Junior
  software roles come later, once this project is ready to show.

## Next

1. Track applications: saved, applied, interview, rejected.
2. Add employers that hire for the target roles.
3. Resume suggestions for a chosen job: small edits, never a full rewrite.
