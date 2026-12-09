# Contributing

How changes are made to the Employee Timesheet App. This is a private project (see
[LICENSE](LICENSE)); these rules are for the people working on it. Start with
[setup](docs/runbooks/setup.md), then read [architecture](docs/architecture.md) and
[requirements](docs/requirements.md).

## How a change is made

1. **One change at a time.** Describe the change; it gets a name (Change 15, Refactor R4, …).
2. **Plan first.** Before any code: explain how the app works today in that area, ask the open
   questions, and agree the plan. Rules that are unclear are asked about, never guessed.
3. **Record the decisions.** Every new rule is a decision with the next number (**D-187**, …):
   a new file in [docs/decisions/](docs/decisions/README.md) (copy the shape of the latest one;
   file name padded, e.g. `D-187-short-title.md`) and a row in the index. A decision that changes
   an earlier one says so, and the earlier file links to it.
4. **Build it** following the conventions below.
5. **Test it.** Every new rule gets tests in the same change, with the next catalogued ID
   (**T-312**, …): the test's docstring starts with its ID, and it gets a row in the table in
   [docs/testing.md](docs/testing.md).
6. **Update the docs**: the user guides and runbooks it affects, the
   [requirements](docs/requirements.md), [architecture](docs/architecture.md) if the structure
   changed, and a [CHANGELOG](CHANGELOG.md) entry.
7. **Run everything** — it must pass:
   ```bash
   bash scripts/test_all.sh          # or: make test
   ```
   This runs ruff, the forgotten-migrations check, Django's check, the unit and integration
   tests with coverage (at least 80 %) and the browser tests. Also start the app
   (`make run`) and click through what changed.
8. **Review and commit.** The project owner reviews the change and commits it.

## Conventions

- **Python only through uv:** `uv run …`; add packages with `uv add`, never pip.
- **Business rules** live in `apps/<app>/services/` as plain, tested functions; views stay thin.
  One rule lives in one place ([architecture → services](docs/architecture.md#the-services-pattern)).
- **Permissions** are checked on the server for every page, filter and download, through
  `apps/directory/services/permissions.py` (pay and costs: `apps/compensation/services/access.py`).
- **Audit:** every manager, admin and payroll action writes an `AuditLog` row; actions by the app
  itself use `system_actor`.
- **Payroll** models live only in the payroll database; no foreign keys across databases; payroll
  records are append-only (supersede, never edit); `publish_period` stays idempotent.
- **Time:** durations are whole minutes; work dates are `DateField`; deadlines are computed in
  `COMPANY_TZ`; weeks and pay periods come from `apps/timesheets/services/calendar.py`, never
  `weekday()` arithmetic.
- **Statuses** are `TextChoices`. **Money** is `Decimal`.
- **Email** goes only through `apps/notifications`: a service calls an `events` hook inside its
  transaction, and the email is sent after the commit, at most once (the email log key). Never
  pay data in an email. Data-building commands run inside `suppressed()`.
- **Design system** (D-176): colours, sizes, spacing and shadows are tokens in
  `static/css/tokens.css` (light and dark); never write a literal colour in a template or in
  `theme.css`. Build pages from the shared components (`templates/includes/`: icon, stat tile,
  status badge, empty state; the classes in `theme.css`) — the style guide `/styleguide/` shows
  them all. A new component or token goes on the style guide in the same change and must read
  well in both themes.
- **Pages change without a reload** (D-179): logged-in pages are boosted by HTMX, and
  `static/js/app.js` swaps only `<main>`. So: every page script is loaded once in
  `templates/base.html` and prepares its page inside `TS.onPage(function () { … })` — never
  put a `<script>` in a page template, and never rely on code that runs once per page load. A
  link or form that answers with a file, or leaves the app (the Admin), gets
  `hx-boost="false"`. Every URL must still answer with a whole page.
- **Motion** (D-180): durations and the curve are tokens (`--ts-motion-fast / base / slow`,
  `--ts-ease`); animate things on the way in only; reduced motion must switch it off.
- **Grid helpers** (D-183, D-184): Copy last week's rows and Fill across are row actions in
  `apps/timesheets/services/grid_rows.py`; they only rewrite the week as typed and never save.
  Fill across decides "would it clash?" with `validation.validate_entries`, never its own rule.
- **Command palette** (D-185): results come only from `apps/directory/services/palette.py`,
  built on `permissions.py`; a new kind of result must link to an existing page the person
  may open, and T-332 must still open every result for every role.
- **Phone day view** (D-186): only hides columns (CSS + `grid.js`); never remove a day's
  fields from the form.
- **Autosave** (D-181): only `weeks.autosave_week` (which calls `save_week`); only on the
  employee's own editable week; never on a manager's edit; never a submit.
- **Front end:** Django templates, Bootstrap 5, HTMX and Chart.js from `static/vendor/`; no
  JavaScript build step and nothing loaded from another site (fonts and icons are vendored). Each app keeps its templates in `apps/<app>/templates/<app>/` and its JS
  in `apps/<app>/static/<app>/`.
- **Migrations** are committed with the change that needs them. Never squash or delete migrations.
- **Style:** `uv run ruff check .` must pass.

## Never

- Never commit `.env`, `db.sqlite3`, `payroll.sqlite3` or `backups/`.
- Never delete, flush or reset the databases. To start over, move them aside
  ([demo data](docs/runbooks/demo-data.md#start-over-with-fresh-demo-data)).
- Never log, print or store a plain password.
- Never point email at a mail server off this Mac or set `EMAIL_ALLOW_EXTERNAL=True` here: the
  demo addresses are fake but their domain may be real (D-175).
- If you change the example `DJANGO_SECRET_KEY` or `DEMO_PASSWORD` in `.env.example`, also update
  `apps/directory/checks.py` and `seed_demo`, which refuse those values.

## Working with Claude Code

The rules Claude Code follows are in [CLAUDE.md](CLAUDE.md). It plans first, records decisions
and tests as above, runs `bash scripts/test_all.sh` until it passes, and reports what changed —
it never commits; the owner does.
