# 5. Fill in applications with Playwright, and never submit them

Date: 2026-12-29

## Decision

JobRadar opens the employer's form in Chrome with Playwright, a tool that controls a
browser from Python. It attaches the resume, fills in what it knows and highlights the rest.
The owner checks the form and clicks Submit.

## Why

- **Not the job boards' APIs.** Greenhouse and Ashby accept applications by API only with the
  employer's own key.
- **Not a browser extension.** It would be a second program to install, and could not easily
  update the dashboard.
- **The owner submits.** An application goes out under their name. Forms also use bot checks,
  and JobRadar does not try to get around them.

- **One stored resume for each kind of job.** Apply picks by words in the job title, and the owner
  can choose another. Writing a new one with AI each time would cost more, vary between
  applications and risk adding something untrue. Small AI edits to a stored resume may come later.

## Safety rules in the code

- Details are typed only on Greenhouse and Ashby addresses. The address is checked again after
  the page loads, in case the link leads somewhere else.
- A question it is unsure about is left blank. Citizenship and clearance questions are always
  left to the owner, and those answers are never remembered.
- Details and remembered answers stay in `private/`, which Git ignores.
- It is off when JobRadar runs behind a password online, because Chrome opens on the computer
  running the server.

## Downsides

- If a job board redesigns its form, some questions will be left blank until the code is updated.
- Attaching a resume uploads it to the job board straight away, before Submit.
- A site may refuse a form that was filled in this way. The owner then applies by hand.
