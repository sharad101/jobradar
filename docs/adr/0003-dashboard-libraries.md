# 3. Libraries for the dashboard

Date: 2026-12-29. Status: accepted.

## Context

The dashboard now saves changes, has two views, and should look good enough to show.

## Decision

- **Tailwind CSS and shadcn/ui** for styling. shadcn copies its components into
  `web/src/components/ui`, so they can be read and changed like any other file.
- **TanStack Query** for server data. It handles loading, errors and caching, and lets a
  change show before the server confirms it. Writing that by hand is easy to get wrong.
- **dnd-kit** for dragging cards. The same moves are in each card's menu.
- **Motion** for list animations. It respects the computer's reduced-motion setting.
- **Plain SVG** for the radar. It needs one formula, not a chart library.
- **No state library or router.** Filters and the current view live in the page address,
  read by one small hook, `use-url-param.ts`.

## Consequences

- The page's main script is about 230 kB compressed. It loads from this computer, so it
  has not been split up. Hosting it online would be a reason to.
- The radar is a picture for people using a mouse. Keyboards and screen readers use the
  list beside it, which has the same jobs and actions.
