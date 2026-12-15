# Timesheet App — instructions for Claude Code

## Source of truth
- What the app must do: docs/requirements.md. How it is built: docs/architecture.md. Every
  decision: docs/decisions/ (one file per decision, D-01 … D-216, index in README.md). Tests:
  docs/testing.md. Follow them exactly; if something is unclear, ask me before guessing.
- If a decision file conflicts with anything else, the decision wins.
- docs/BUILD_GUIDE.md is the historical build log (phase prompts, Part A/C); its B.x and D.x
  headings only point to the new pages. Don't add new rules there.
- Build only the change I ask for. Stop when that change is done.

## Stack (do not substitute without asking)
Python 3.13 via uv; Django 5.2 LTS; two PostgreSQL databases only (psycopg 3; default = timesheet,
payroll = timesheet_payroll, which also holds pay) with a database router, each with an owner and an
app login (D-206–D-208); with no address set, the Docker db on 127.0.0.1:5433; django-environ; argon2-cffi (Argon2 password hashing);
django-axes; Faker; Django templates + Bootstrap 5 + HTMX + Chart.js, the Inter font and Lucide
icons (all vendored in static/vendor with their licences; no JS build step, no CDN); pytest, pytest-django, factory_boy, time-machine,
pytest-cov, Playwright for Python; Ruff. Email uses Django's own mail framework (no extra
package); Mailpit (installed by the owner, never by you) is the local test inbox.

## Conventions
- Apps (in apps/): directory, timesheets, projects, compensation, payroll, audit, analytics,
  reports, notifications. Settings package: config/settings/.
- Every app uses a services package: <app>/services/<module>.py (e.g. apps/payroll/services/publish.py,
  apps/analytics/services/metrics.py); never a single services.py. Business rules live there as plain,
  tested functions. Views stay thin.
- Every view enforces permissions server-side via apps/directory/services/permissions.py.
- Payroll models and pay (compensation) live only in the payroll database; no foreign keys across databases; payroll
  records are append-only as defined in D-15 (supersede, never edit). publish_period must be idempotent.
- Pay period registers (D-132–D-138): OPEN/READY are worked out live; only "Finalize & export"
  (apps/payroll/services/register/ → finalize) creates a batch and saves the frozen register and
  lines; all register numbers come from PayrollWeek/PayrollAdjustment records. "Who must be
  approved" is approvals.must_be_approved, nowhere else. A register is READY only when everyone
  is approved (D-142). When an approver may approve / reject / edit is
  approvals.decision_blockers / edit_blockers only (Change 9, D-139–D-141); an edit from
  Approvals never sets submitted_at (that keeps "not submitted by employee" and MISSED).
- Passwords: Argon2 first in PASSWORD_HASHERS; never log, print or store plain passwords.
- Durations are integer minutes; work dates are DateField; deadlines computed in COMPANY_TZ.
- Weeks run Sunday–Saturday and are identified by their Sunday; pay periods start on the Sunday
  PAY_PERIOD_ANCHOR (D-111, D-113). Use apps/timesheets/services/calendar.py, never weekday() arithmetic.
- Weekly grid row actions (change project/category, delete row) only rewrite the week as typed
  through apps/timesheets/services/grid_rows.py and re-draw the grid; nothing is saved until the week is
  saved through save_week / edit_directly, where every entry rule and the audit live (D-129, D-130).
- Use TextChoices for all statuses. Every manager/admin/payroll action writes an AuditLog row
  (system actions use system_actor instead of actor, D-14).
- Project work is booked to a project and a task (D-148–D-152): the task rule lives only in
  apps/timesheets/services/validation.py with apps/projects/services/tasks.py; the charge code
  "<project>-<task>" is computed by tasks.charge_code, never stored. Payroll never sees tasks.
- Project codes are the company's own (Change 20, D-217; the app numbers nothing): every typed
  code goes through apps/projects/services/codes.py only (normalize: capitals, no spaces; the
  format is PROJECT_CODE_PATTERN / PROJECT_CODE_FORMAT; unique; empty = "Code pending", never a
  made-up code, D-220 — show it with Project.code_label / str(project) / reference). Sort projects
  with Project.BY_CODE (database) or Project.sort_key (Python), never by id; key totals and links
  by the project's id, never by its code. Audit rows name a project by codes.audit_id. Project
  search matching lives only in projects.search_projects (D-157).
- A missing project added from a week grid (D-218): only apps/projects/services/added_projects.py
  (similar names, the optional daily limit PROJECT_ADDS_PER_DAY, the standard tasks, the HR email
  events.project_added) through POST /projects/add/ (permissions.can_add_project). HR's review and
  merge (D-219): review.py and merge.py only (permissions.can_review_projects); a merge changes
  only the entries' project, never hours, approvals or payroll; the week form reads a merged
  project as its target (merge.current_projects). The projects file takes codes as given (D-221).
- Tasks (Change 21, D-223–D-227) follow the project rules and reuse their pieces: task codes
  through codes.TASKS only (TASK_CODE_PATTERN / TASK_CODE_FORMAT; empty = Code pending, shown
  with Task.code_label / str(task) / reference; sort with Task.BY_ORDER / Task.sort_key); a
  task is known by its id, never by its code (grid row keys PROJECT:<project id>:<task id>, the
  posted task read only by tasks.task_reader, totals keyed by id); messages name a row with
  tasks.row_name. A new project starts with tasks.standard_tasks (Task.standard), never every
  active task. A missing task from a week grid: only apps/projects/services/added_tasks.py
  (add_task, use_task, TASK_ADDS_PER_DAY, events.task_added) through GET /projects/tasks/ and
  /projects/tasks/add/ (permissions.can_add_task); what adding a project and a task share is
  adding.py; the Project and Task boxes are one script (projects/search_box.js). HR's Tasks to
  review, Make available on all projects and the task merge: review.py and merge.py only
  (permissions.can_review_projects); a task merge changes only the entries' task.
- Reports → Project hours (D-160–D-164): every number comes from
  apps/reports/services/project_report/ (page, Excel and CSV alike; who is in it only from
  report_people; which People / Group by choices are offered only from scope_options /
  group_options, D-165); report_files.py only lays out files, with safe_cell text, no reasons,
  and one EXPORT audit row per download.
- Pay (D-166, D-167): only through apps/compensation/services/pay.py (rate in force by date, suggested
  salary ÷ 2,080, labour_cost) and pay_import.py; PayRecord is append-only history (a change or
  correction is a new record); Decimal cents, never float; only admins see salaries or pay
  history (can_manage_pay); never log an amount. PayRecord is in the payroll database (D-207): people
  by number (employee_id, created_by_id), a pay write and its audit row only inside
  locks.both_databases(), audit rows of pay hold pay record numbers, never an amount (the Audit log
  page reads them through pay.audit_amounts). Costs (D-169–D-171): only from
  apps/reports/services/project_costs.py, APPROVED hours only, rounded per entry; managers see
  their tree, payroll and admins everyone (can_see_costs / can_see_everyones_costs).
- Email (D-175): only through apps/notifications. A service calls its hook
  (approvals.notifications().<event>, which imports notifications/services/events.py on use)
  inside its transaction; the email is built from the action's audit row and sent only after
  the commit (send.queue → transaction.on_commit), at most once per EmailLog key; a mail error
  is logged and never blocks or undoes the action. The approver(s) are
  permissions.approvers_for. Never pay, rates or costs in an email. NOTIFICATIONS_ENABLED is off
  by default; seed_demo, import_employees, sync_payroll and build_registers run inside
  switch.suppressed(). Safety: only COMPANY_EMAIL_DOMAIN addresses of active employees; while
  EMAIL_LOCAL_ONLY is on, only the console/locmem/file/dummy backends or SMTP on
  localhost/127.0.0.1 (Mailpit) — anything else is refused (check notifications.E001 and at
  send time) unless EMAIL_ALLOW_EXTERNAL=True; never set that, never send real email, never
  install Mailpit or the launchd job (scripts/launchd/com.timesheet.reminders.plist). The
  reminder is manage.py send_timesheet_reminders (reminders.send_reminders, also Admin → Email
  logs → Send reminders now). Tests use the mail_on fixture (in-memory mailbox).
- Design system (D-176): every colour, size, spacing, radius and shadow is a token in
  static/css/tokens.css with a light and a dark value ([data-bs-theme]); theme.css and page
  templates use only tokens — never a literal colour (T-298 checks). Build pages from the
  shared components: templates/includes/{icon,stat_tile,status_badge,empty_state}.html and the
  classes in theme.css (page-header, card, stat-tiles, table-zebra, filter-tabs, filter-bar, cell-dialog,
  toasts …); a new component or token is added to the style guide (/styleguide/, admins only)
  in the same change and must be WCAG AA in both themes. Icons only through includes/icon.html
  (Lucide sprite; add missing ones to static/vendor/lucide/sprite.svg), always with a text label
  or aria-label. Every page extends templates/base.html (sidebar, top bar, toasts); the sidebar's
  groups and items are apps/directory/services/navigation.py — it adds labels and icons only,
  permissions.menu_for decides what a person sees, and every page still checks access itself.
  Messages after an action are Django messages (shown as toasts). Theme and collapsed sidebar
  are remembered in the browser only (static/js/theme-init.js, app.js). Charts get their colours
  from static/js/charts.js (TS.chartTheme()). Nothing is loaded from another site. A UI change
  is checked in light and dark, desktop and phone, with scripts/visual_review.
- Page width, filters, Admin, emails (D-178): every page uses the one `.app-main` width
  (`--ts-max-width`) and starts beside the sidebar — never give a page its own width or centre
  it. A page's filters are a `.filter-bar` of `.filter-field`s (label above the control) with
  the Apply button in `.filter-actions`, in the same row. The Django Admin is styled only by
  static/css/admin.css (tokens only). templates/500.html and the email templates are the only
  files with literal colours; they must equal the tokens' values (T-310). The sidebar group
  shown before the page in the top bar is navigation.CRUMB_GROUPS.
- Pages without a reload (D-179): logged-in pages are boosted (`<body hx-boost>`); static/js/app.js
  swaps only `<main id="main">` and copies the sidebar's active item, the breadcrumbs (#crumbs)
  and the toasts; Back/Forward re-fetch the app shell (`hx-history-elt`, history cache off).
  Every URL still answers with a whole page. Every page script is loaded once in base.html and
  prepares its page inside `TS.onPage(...)` (first load, every swap, Back/Forward) — never a
  `<script>` in a page template, never code that assumes one load per page. A link or form that
  answers with a file or leaves the app (downloads, Log out, the Admin) carries
  `hx-boost="false"` (T-315 checks every template). Charts are destroyed on `ts:pageleave`.
  A background request (fetch or htmx.ajax) must never put the login page on the page: check
  `TS.loginExpired(url)` and call `TS.toLogin()` (non-boosted HTMX swaps are covered in app.js).
  Unsaved grid changes are guarded for in-app links (`htmx:confirm`), Back/Forward (`popstate`,
  before HTMX's listener) and the tab (`beforeunload`) — all in timesheets/grid.js.
- Motion (D-180): durations and the curve are tokens (--ts-motion-fast/base/slow, --ts-ease);
  things animate on the way in only; the reduced-motion rule must keep switching it all off.
- Autosave (D-181): only weeks.autosave_week (→ save_week, submit=False) through
  POST /timesheets/<week>/autosave/; only the employee's own editable week has
  `data-autosave-url`; never on Edit directly or the Approvals edit; never a submit, never an
  email; no audit row for a draft, one UPDATE row marked `"autosave": true` per changed save of
  a reopened week. Save draft and Submit must keep working without JavaScript.
- Grid helpers (D-183, D-184): "Copy last week's rows" (rows only, never hours; only the
  employee's own week while it has no rows; grid_rows.copy_last_week / rows_from_week) and
  "Copy to other weekdays" (grid_rows.fill_across: Mon–Fri, skips a day when the row has time
  there or validate_entries finds a new problem that day) are row actions through
  views/weeks.row_action(employee=…, own=…): they rewrite the week as typed, never save.
- Command palette (D-185): GET /search/ → apps/directory/services/palette.py only; pages are
  the person's sidebar (menu_for + navigation.sidebar), people come from team_scope (managers,
  admins → Team member page) or, for payroll, everyone → the latest finished register with
  ?employee=; names and Employee IDs only, never pay; it links to existing pages and grants
  nothing (T-332 opens every result for every role).
- Phone day view (D-186): below 576 px grid.js shows one day (data-day-shown, .is-day-view);
  CSS only hides columns — every day's fields stay in the form.
- Keyboard (D-182): grid arrow keys live in timesheets/grid.js; a new shortcut is added to
  templates/includes/shortcuts.html (the "?" dialog, static/js/keyboard.js) in the same change.
- Small UI additions (D-177): Approvals count tiles and filter tabs come only from
  approvals.list_summary / PeriodRow.filters and never decide who can approve; "Waiting for you"
  only from pending.waiting_for; today's column from views/weeks.today_column.
- Layout (D-173, D-174): every app is in apps/ and imported as apps.<app>, with its label
  unchanged (directory, timesheets, projects, compensation, payroll, audit, analytics,
  reports, notifications). Projects and tasks are apps.projects; pay is apps.compensation (salary permissions
  in apps/compensation/services/access.py); Project hours and Project budget are apps.reports.
  Each app keeps its templates in apps/<app>/templates/<app>/ and its JS in
  apps/<app>/static/<app>/; only site-wide files stay in templates/ and static/. A model moved
  to another app keeps its table (Meta.db_table) and moves with state-only migrations
  (SeparateDatabaseAndState). Settings are config/settings/{base,local,test,production}.py
  (local is the default, pytest uses test, production is a skeleton not used yet). An app with
  several view files has a views/ package (apps/timesheets/views/{weeks,approvals,requests}.py,
  apps/analytics/views/{dashboard,team}.py). A big service may be a package whose
  __init__.py re-exports its public names (apps/directory/services/demo/,
  apps/reports/services/project_report/, apps/payroll/services/register/). Tests live in
  tests/<app>/unit/ and tests/<app>/integration/, whole-site checks in tests/site/, browser tests
  in tests/e2e/test_<area>.py with shared helpers in tests/e2e/helpers.py.
- Tests: follow docs/testing.md (layout, test IDs, factories, fixed clock). Every new rule gets
  tests in the same change. New catalogued tests continue at T-491 and get a row in the
  docs/testing.md table (D-16). Each catalogued test's docstring starts with its ID (D-17).
- Decisions: a new decision takes the next number (D-235 …) as a new file
  docs/decisions/D-NNN-<short-title>.md (same shape as the others) plus a row in
  docs/decisions/README.md; when it changes an earlier decision, say so and link it from the
  earlier file.
- Docs: each change updates the user guides, runbooks, requirements and architecture it affects,
  and adds a CHANGELOG.md entry (and a row in the BUILD_GUIDE Build progress table).
- Safety rails (D-187): `.pre-commit-config.yaml` (owner turns it on with `make hooks`; never
  run `pre-commit install` yourself) refuses .env* (except .env.example), *.sqlite3, backups/
  and secret-looking values (scripts/hooks/no_secrets.py — a new fake value for docs or tools
  goes in its ALLOWED_VALUES; tests/ is not scanned), runs Ruff lint + format (the locked
  Ruff) and whitespace fixes that never touch templates or static/vendor. `.github/workflows/ci.yml`
  runs the same checks, a history secrets scan, scripts/test_all.sh and scripts/audit.sh with
  NO secrets: never add `${{ secrets.* }}`, an artifact upload, an environment dump, a .env,
  seed_demo or migrate there, and keep every action pinned to a commit (T-339). Package updates
  follow docs/runbooks/updating-packages.md: stay on Django 5.2 LTS / Python 3.13; a major
  version only alone and only without a migration or behaviour difference; an update that
  brings a migration stops until the owner decides; vendored front-end files only for a
  security or relevant bug fix (T-340 keeps static/vendor/README.md true).
- PostgreSQL only (D-188, D-206): config/settings/databases.py reads DATABASE_URL /
  PAYROLL_DATABASE_URL (app logins) and DATABASE_OWNER_URL / PAYROLL_DATABASE_OWNER_URL (owners,
  with TIMESHEET_DB_LOGIN=owner); none set = the Docker db on 127.0.0.1:TIMESHEET_DB_PORT (5433),
  which tasks.py `database` starts (run, test, test-fast, e2e, migrate, demo, backup, restore call it).
  Never add SQLite back. No raw SQL and no database-specific function — the two exceptions are
  apps/payroll/services/locks.py (`one_writer()`, first in every `transaction.atomic(using="payroll")`)
  and apps/directory/services/db_logins.py (the app logins' rights). Everything that changes
  one person's weeks or period approval calls `approvals.lock_person(employee)` first inside
  its transaction. Order by start time with `TimeEntry.BY_START_TIME` (empty first), and end a
  name ordering with a unique key ("pk"). PostgreSQL databases are created in "C" sort order
  (check directory.W002). A value must fit its column (PostgreSQL refuses): check lengths before
  saving. A browser test that reads the
  database after a click calls helpers.forget_toasts(page) before the click (T-342).
- Docker and any OS (D-189, D-190): `compose.yaml` (web = Django's own server, db = PostgreSQL in
  "C" order with the volume, mailpit on web's network so mail stays on localhost — never add a
  mail host name to the D-175 rule; tests = profile `tools`) is for local development only;
  settings come from docker.env (each person's copy of docker.env.example; never create, read
  or edit docker.env, never write a password or key into compose.yaml or the Dockerfile; a new
  fake value goes in no_secrets ALLOWED_VALUES). Images: locked packages (`uv sync --locked`),
  user `app`, base images pinned by digest, nothing private (.dockerignore,
  scripts/check_image.py). Every everyday command exists in the Makefile AND tasks.py under
  the same name (standard library, no shell; T-354), and `tasks.py test` = scripts/test_all.sh.
  No Mac-only tool or path in apps/, config/, tasks.py or the Docker files (T-355). No
  scheduler, web server, real mail, backup or hosting choice is made here: those are the
  team's (docs/handover.md, "NOT DONE"). When testing with Docker use a project name of your
  own (`-p timesheet-<something>`), remove what you started, and say what is left.
- Dates from a request, saved copies, the error log, browser tests (Refactor R4c, D-191–D-195):
  a pay period that payroll acts on is checked only by apps/payroll/services/register/periods.py
  (`check_period` / `period_problem`: a real period start, ended, not before `first_period`) —
  first in every action that takes a period; a week handed to a service is checked by
  `calendar.check_week_start` (Sunday) first, and a date read from a form is never trusted
  to be a week or a period. Every answer to a logged-in person carries `Cache-Control:
  no-store` (apps/directory/middleware.py NoStoreMiddleware; static files excepted): never
  mark a logged-in page cacheable. Server errors go to the console through
  apps/directory/logs.py (traceback and kind of error only): never log form data, a password,
  an amount or the text of a database error. js/app.js marks a ready page with
  `data-ts-ready` on `<html>` (set after `startPage()`, taken away while a boosted request is
  on its way): keep it true in every new way a page can start or stay. Browser tests get
  their pages only from `tests/e2e/conftest.new_context` (clicks wait for that mark; no
  `browser.new_context` in a test, no sleeps; T-357); a step that is not a click uses
  `page_ready(page)`; every login goes through `log_in` / `log_in_here` (a whole new page is
  visible before its scripts have run). A new page is covered by T-365 (login needed) and T-363 (no-store)
  without being listed.
- First day in Docker (D-196): the `web` image holds no test tools — a task in tasks.py that
  needs one calls `needs(tool, task)` first (it names `docker compose run --rm tests python
  tasks.py <task>`); docs never say lint or tests run in `web`. `docker-start` names an
  unchanged example value of docker.env in its first line (read from docker.env.example,
  never from a private file). One address in docs and example settings: http://127.0.0.1:8000
  (inbox :8025), never localhost.
- Login safety (Change 16, D-197–D-201; Change 19, D-215, D-216): a login is made only with a
  one-time link to the company address — "Create your login" (services/self_signup.py) or an
  HR invitation (invitations.py), both → invitations.accept → signup.create_account — or
  `createsuperuser`; never add another way. "Create your login" and "Forgot your password?"
  answer the same for every address, take at least the same time and share one request count
  (services/link_requests.py); an unknown address is audited only as a fingerprint. A login
  with the HR admin or payroll role emails the other HR admins (events.role_login_created). Every one-time link goes through services/links.py (hash only,
  once, expiry, one open per person; opening it never uses it up) and its secret is never
  logged, audited or shown. "Forgot your password?" answers the same for every address
  (password_reset.py); don't add a message that tells who has an account. When a login ends is
  services/sessions.py + SessionTimeoutMiddleware only; a request a page makes by itself sends
  `X-Not-Activity` (TS.quiet) so it doesn't keep the login alive. A page that can hold typed
  but unsaved hours listens to `ts:loginending` (save) and `ts:loginended` (keep), see grid.js;
  never keep pay in the browser. Lockout rules are services/lockout.py only (LockoutHandler for
  django-axes), the client's address client_address.py only (TRUSTED_PROXY_COUNT).
  config/settings/test.py makes logins last a year: a test of the rule sets the real times.
- Who viewed pay (D-202): every page or file that shows a salary, a rate, a cost or payroll
  hours calls apps/audit/services/pay_views.record_view once, after the permission check and
  before anything is sent (no row, no page); never an amount in it. PayView is append-only and
  read only in Admin → Pay views. T-402 fails for a page that shows pay without a row, and for a
  new payroll, pay or budget address that isn't classified there.
- Real data import (D-203) and Admin → Data uploads (Change 22, D-228 – D-234): every file is
  read by apps/directory/services/uploads.py (CSV and .xlsx) and goes through the one flow of
  apps/directory/import_pages.py (KINDS: teams, employees, projects, tasks, pay; the pages are
  apps/directory/upload_pages.py on the Admin site; old import addresses only redirect or post
  there): kept in upload_history first, matched by column_matching (a Spec per kind; the page
  only when a column is unknown), checked by data_import.check (which runs, measures with
  upload_warnings and undoes) and confirmed by data_import.confirm (refused with warnings unless
  ticked). The rules of a file are its own service's only: team_import, importer,
  apps/projects/services/project_import and task_import (the shared code-or-name rule is
  file_lookup.Lookup), apps/compensation/services/pay_import; each also gives its current_rows()
  for Download current data (downloads.py only lays out the Excel; uploaded back unchanged it must
  change nothing, T-484). A new column goes into that service's REQUIRED or OPTIONAL, its matching
  Spec, its template in data/import-templates/ and the runbook's table in the same change
  (T-415). Upload history: a kept pay file only in the payroll database (PayUploadFile), files
  removed after UPLOAD_FILES_KEEP_DAYS (remove_expired, audited); never an amount in a summary
  or warning; a pay download or kept pay file records a Pay view first. The HR guide is
  docs/runbooks/maintaining-data.md, shown in the Admin by services/guide.py: keep it within
  guide.problems() (T-488); its pictures come from scripts/visual_review/test_guide_pictures.py.
  Imports never email and never make accounts. Only made-up files in the repository.
- The company's employee file (Change 18, D-210 – D-212): its columns are matched by HR on the
  upload page (services/column_matching.py, saved in ImportMatching, values read by
  file_values.py: name split, date formats, the day/month question); every rule about the values
  stays in importer.import_employees. No file ever sets is_admin or is_payroll (D-211): roles
  only on the employee's Admin page; the first HR admin only by createsuperuser while no active
  admin exists. Who may import is permissions.can_import only. A passed end date ends
  employment with rules.ending_problems (shared with Admin → Deactivate); a future one keeps the
  person active; people missing from a file are only listed. Only made-up example files, in
  data/import-examples/.
- Hours after the last working day (D-213): kept, never counted. The one rule is
  calendar.after_last_day / TimeEntry.objects.counted(): every new total of hours must use it.
  A save keeps those hours as saved (validation.keep_after_last_day); an end date that is set or
  moved goes through timesheets/services/last_day.moved (audit row "HoursAfterLastDay", payroll
  republished after commit with recheck_from; corrections only as adjustments in the next
  register, never an edit of an old one).
- Tasks that need the tables (demo, reminders) call tasks.tables_ready first: migrate on your own
  computer, wait for the web container in Docker (D-214).
- Demo guard (D-204): seed_demo starts with demo/guard.check_demo_allowed; a new app with tables
  is added to OUR_APPS there; never read DEMO_ALLOWED from the environment.
- Database logins (D-205, D-208): each database has an OWNER (migrations, backups) and an APP login
  (the app; rows only), made by docker/postgres/10-create-databases.sql (also used by ci.yml). The
  app login's rights are set only by db_logins.py after every migrate: rows everywhere, but only
  read + add in audit_auditlog, audit_payview and compensation_payrecord (a new append-only table
  goes into db_logins.APPEND_ONLY). Audit rows are only ever added: set created_at with
  log.build(at=…), never update one. `migrate` refuses the app login (use make migrate); never
  run the app with an owner. The unit and integration tests run as the app login (conftest
  app_login); a test's own setup that needs the owner uses tests.factories.owner_rights. Salaries
  are in the PAYROLL database (D-207).
- Backups (D-209): only apps/directory/services/backups.py (make backup / make restore, both
  databases together into backups/postgres/<date-time>/, checksums; restore refuses one without
  the other, takes a safety backup, one transaction per database). Backups hold pay. A copy
  with only docker.env (no .env, no DATABASE_URL) runs them in a one-off web container
  (tasks.owners_in_a_container, D-222) that reads docker.env itself: never read docker.env or
  print a setting on the host to make them work.
- Never commit .env, docker.env, the old *.sqlite3 files or backups/. Keep .env.example up to date; if you change
  its DJANGO_SECRET_KEY or DEMO_PASSWORD example values, update apps/directory/checks.py and seed_demo
  (they refuse those values, D-145, D-146; T-225/T-226 check they match).
- Always run Python through uv (`uv run ...`); add packages with `uv add`, never pip.

## Commands
- make help                                                # lists the everyday commands below
- uv run python tasks.py                                   # the same tasks without make or bash (any OS)
- docker compose up -d --build / docker compose run --rm tests   # the app / the tests in Docker, on PostgreSQL
- make run                                                  # starts PostgreSQL in Docker, migrates, http://127.0.0.1:8000
- make migrate                                              # both databases, as their owners
- make demo                                                 # seed_demo
- make database                                             # just start the Docker PostgreSQL (127.0.0.1:5433)
- uv run pytest -m "not e2e"                              # fast tests
- bash scripts/test_all.sh                                # everything (lint, checks, coverage, e2e)
- make backup / make restore BACKUP=backups/postgres/<date-time>   # both databases together (pay inside)
- uv run python manage.py build_registers                 # registers for periods exported before Change 8
- uv run python manage.py sync_payroll                    # repair payroll (records, adjustments, registers)
- make hooks-run                                           # the pre-commit checks on every file + history secrets scan
- make audit                                               # known vulnerabilities in the locked packages (pip-audit)
- uv run python manage.py send_timesheet_reminders --dry-run   # who gets this week's reminder (make reminders-dry-run)

## Definition of done for each change
1. `bash scripts/test_all.sh` passes (once it exists; before that: ruff + pytest).
2. The server starts without errors.
3. Summarize what changed, list the new test IDs, and give me exact browser steps to verify.
4. Never delete, flush or restore the databases (nor the old db.sqlite3 / payroll.sqlite3 files and
   backups/), or squash/delete migrations, without asking me.
