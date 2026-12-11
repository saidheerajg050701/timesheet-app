# D-191: Refactor R4c – browser tests wait until a page is ready

- **Status:** Accepted
- **Area:** Testing
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part A (`745b34e`)
- **Recorded:** 2026-12-10

## Context

The readiness review ran the browser tests in Docker on PostgreSQL. T-323 ("login expired, then
Back") failed 5 of 12 times on a busy Mac and once on GitHub; T-149 failed once. Slowing the test
browser's downloads reproduced both every time, and a trace showed two causes:

1. **A click before the page's scripts had arrived.** A page is drawn before `htmx.min.js` and
   `js/app.js` are loaded. A sidebar link clicked in that moment is an ordinary link (a whole
   page load, not a page change without a reload), and a grid cell clicked then opens nothing.
2. **A click on the page that is leaving.** After "Edit directly" the test looked for a grid
   cell at once and found the one on the page it was leaving.

Neither is a fault a person would notice: an early click simply loads the page the ordinary way.

## Decision

**The app says when a page is ready.** `js/app.js` sets `data-ts-ready` on `<html>` when a page's
scripts have run — first load, every page change without a reload, Back / Forward — and takes it
away from the moment a boosted link or form starts leaving until the next page has been
started (or the request failed and the page stays). Nothing shows it and no style uses it.

**The test browser cannot click before that.** Every browser test gets its pages from
`tests/e2e/conftest.py: new_context`, which adds one rule to each page: while `<html>` has no
`data-ts-ready`, nothing can be clicked. Playwright waits for a click to become possible, so
every click of every test waits for the page to be ready — no sleeps, no per-test waits. Pages
without `app.js` (the Django Admin) count as ready when loaded. `page_ready(page)` is the same
wait for a step that is not a click. No browser test opens a context of its own (T-357).

Proof at the time: the whole browser suite with slowed downloads (which failed T-323 and T-149
every time before) passes; see the CHANGELOG for the repeat runs on both databases.

**Added after Change 16: a login loads a whole new page.** T-394 failed once on GitHub (and
every time with a slowed browser): after "Log in" it waited until it could see the new page, then
read the browser's storage, but a page can be seen before its scripts have run. A page change
without a reload has no such gap: it is drawn and started in one step. So:

- Every login in a browser test goes through `conftest.log_in_here`, the only place that presses
  "Log in". It waits for the new page to load and to be ready.
- What the app shows only for a moment ("Your login has expired", 1.2 seconds) is checked inside
  `helpers.login_page_held(page)`, which keeps the page there until the checks are done.
- "Saved at …" also appears for a new row without hours. A test that then reads the database
  waits for something only its own save can show (the status "Draft", the next page).

## Consequences

- **Checked by:** [T-357](../testing.md#t-357); and by every browser test, which now runs through it
- **Cited in code:** [`static/js/app.js`](../../static/js/app.js), [`tests/e2e/conftest.py`](../../tests/e2e/conftest.py)
- **Related decisions:** [D-179](D-179-change-15-pages-without-a-reload.md), [D-94](D-094-e2e-tests.md), [D-188](D-188-refactor-r4b-postgresql-support.md)
