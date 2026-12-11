# D-200: Change 16 – a login ends by itself

- **Status:** Accepted
- **Area:** Login
- **From:** Change 16 – ready for real data, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

A login lasted 14 days, whether or not anyone was there. On an unattended computer that shows
hours, hourly rates or salaries to whoever walks by. But a login that ends must not silently
throw away hours someone typed.

## Decision

**The server ends a login** (`apps/directory/services/sessions.py`, `SessionTimeoutMiddleware`) after
`SESSION_IDLE_MINUTES` (30) without activity and `SESSION_MAX_HOURS` (12) after logging in. The
page asked for then leads to the login page as ever, which says why.

**Activity** is any request the person causes. What a page sends by itself — asking how long is
left (`GET /session/`), saving just before the end (header `X-Not-Activity`) — isn't.
`static/js/session.js` (every page, the Admin included) tells the server about typing that needs
no request (`POST /session/`), warns two minutes before with "Stay logged in", and asks the
server first, so working in another tab keeps every tab alive.

**Hours.** When the warning appears the open week saves itself, also with a day's box open. What
can't be saved (a half-typed time; Edit directly, which never saves itself) stays in that browser
tab (`sessionStorage`: the week's form fields as typed, who typed them, which page). After the
same person logs in, the page offers **Restore** or **Discard**. Restore draws the grid again
through the row actions ([D-129](D-129-row-actions.md)) and saves nothing by itself, so every entry rule still
applies. Someone else logging in, Discard, and closing the tab remove it. Pay is never kept.

## Consequences

- The note "what you changed will have to be entered again" of [D-181](D-181-change-15-autosave-on-the-weekly-grid.md) is gone.
- Tests move the clock by days, so `config/settings/test.py` sets both times to a year; the
  tests of this rule set the real ones.
- **Checked by:** [T-384](../testing.md#t-384), [T-385](../testing.md#t-385), [T-386](../testing.md#t-386), [T-393](../testing.md#t-393), [T-394](../testing.md#t-394), [T-396](../testing.md#t-396)
- **Cited in code:** [`apps/directory/services/sessions.py`](../../apps/directory/services/sessions.py), [`apps/directory/middleware.py`](../../apps/directory/middleware.py), [`static/js/session.js`](../../static/js/session.js), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py)
- **Related decisions:** [D-179](D-179-change-15-pages-without-a-reload.md), [D-181](D-181-change-15-autosave-on-the-weekly-grid.md), [D-192](D-192-refactor-r4c-browsers-keep-no-copy-of-a-logged-in-page.md)
