# D-179: Change 15 – pages change without a full reload

- **Status:** Accepted
- **Area:** UI
- **From:** Change 15 (UI-2) – Smooth interactions, Part A (not committed yet)
- **Recorded:** 2026-12-08

## Context

Until now every click loaded a whole new page: the sidebar and top bar were drawn again, and
the screen flashed. Change 15 makes the app feel continuous without changing a rule, a
permission, a number or a URL. It builds on the layout of
[D-176](D-176-change-14-design-system-sidebar-layout-and-dark-mode.md). HTMX (already
vendored) can do this; no new library is added and there is still no build step.

## Decision

**Boosting.** For logged-in people `<body>` carries `hx-boost="true"`: HTMX fetches a clicked
link or a sent form itself. The server is unchanged — every URL still answers with the same
whole page, so deep links, reload and a browser without JavaScript work as before. From the
answer, `static/js/app.js` puts only `<main id="main">` on the page and copies the parts of
the layout that depend on the page: the sidebar links' active item and badge, the breadcrumbs
(`#crumbs`), the user menu's current item, and the messages (toasts; the previous page's
messages are removed, as after a reload). HTMX sets the title and the address. A hidden
`#route-status` announces the new page to screen readers, and the keyboard focus moves to the
content when the element that had it is gone.

**What is never boosted** (`hx-boost="false"`, an ordinary load): every link or form that
answers with a file (payroll CSVs, report Excel / CSV, "Download all periods"), Log out, and
the Admin site link (the sidebar entry's `outside` flag). Visitors' pages (login, sign-up)
are not boosted at all. An answer that is not an app page — the login page after the session
ended, a server error — is opened the ordinary way; "Not allowed" and "Not found" are app
pages and show inside the layout. If the server cannot be reached, a toast says so. A form
whose save fails on the server (500) leaves the page as it is and a toast says so.

**When the login has expired.** A link, a button or Back lands on the real login page, which
returns the person to the page they asked for (`/login/?next=…`). A request the page makes
in the background — the grid saving itself, its day summary, a row action, a new row, the
project search — is answered by the server with the login page; that is never put on the
page. `TS.loginExpired(url)` recognises it, `TS.toLogin()` says "Your login has expired.
Taking you to the login page…" and goes there with `next` set to the page the person is on.
What was typed since the last save cannot be saved any more (as before, when Save draft met an
expired login).

**Back and Forward.** The app shell is HTMX's history element (`hx-history-elt`) and the
history cache is off (`historyCacheSize: 0`): Back / Forward ask the server for that page again
and replace the shell, without a reload. Nothing is kept in the browser's storage, so a
shared computer holds no copies of timesheets or registers and Back never shows old data.

**Page scripts.** A script that ran once per page load would not run after a swap. So every
page script is loaded once, in `base.html`, and prepares its page through `TS.onPage(fn)`:
`fn` runs at the first load, after every swap and after Back / Forward. No page template has
a `<script>` of its own. Document-wide listeners stay bound once. When a page leaves,
`ts:pageleave` is announced and `static/js/charts.js` destroys its charts; the theme switch
keeps re-colouring the charts of the page shown. Selects that submitted their form with
`form.submit()` now use `requestSubmit()`, which HTMX can boost.

**Unsaved changes.** The browser's "leave this page?" question is not asked for a click
inside the app any more (nothing is unloaded), so the weekly grid asks itself (`htmx:confirm`):
on a week that saves itself ([D-181](D-181-change-15-autosave-on-the-weekly-grid.md)) it
saves first and only asks if that fails; on a manager's edit, which never saves itself, it
asks "This week has changes that are not saved. Leave without saving them?". Closing the tab
or reloading still gets the browser's own question.

**Back and Forward with unsaved changes.** Inside the app the browser's question is not asked
for Back either, and the browser has already moved to the other address when it tells the
page. So the grid listens before HTMX does (`popstate`): with unsaved changes it stops HTMX
from loading the other page and puts this page's address back; a week that saves itself is
saved first, and only if that fails is the question asked; a manager's edit asks at once.
Staying keeps the page, its address and what was typed; leaving goes on to where the browser
was heading.

## Consequences

- **Checked by:** [T-315](../testing.md#t-315), [T-316](../testing.md#t-316), [T-318](../testing.md#t-318), [T-319](../testing.md#t-319), [T-321](../testing.md#t-321), [T-323](../testing.md#t-323), [T-324](../testing.md#t-324), [T-325](../testing.md#t-325), [T-326](../testing.md#t-326), [T-327](../testing.md#t-327); [T-167](../testing.md#t-167) updated (the week saves itself, so leaving asks nothing)
- **Cited in code:** [`templates/base.html`](../../templates/base.html), [`static/js/app.js`](../../static/js/app.js), [`static/js/charts.js`](../../static/js/charts.js), [`apps/directory/services/navigation.py`](../../apps/directory/services/navigation.py), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js)
