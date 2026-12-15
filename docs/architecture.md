# Architecture

How the Employee Timesheet App is built: its apps, its two databases, how a request travels
through the code, where the rules live, who may see what, and why payroll records never change.
Decisions are linked as D-xx ([index](decisions/README.md)); a decision wins over this page.

- [Big picture](#big-picture)
- [The apps](#the-apps)
- [Two databases and the router](#two-databases-and-the-router)
- [How a request is handled](#how-a-request-is-handled)
- [The services pattern](#the-services-pattern)
- [Permissions](#permissions)
- [Timesheet status flow](#timesheet-status-flow)
- [Payroll: append-only by design](#payroll-append-only-by-design)
- [Notifications (email)](#notifications-email)
- [Data model](#data-model)
- [Pages](#pages)
- [Settings and configuration](#settings-and-configuration)
- [Folder layout](#folder-layout)
- [Front end and design system](#front-end-and-design-system)
- [Tech stack](#tech-stack)

## Big picture

A Django 5.2 web app that runs on one computer. People log in with their company email; every
page is rendered on the server (Django templates + Bootstrap 5), with small interactive parts
done by HTMX and a few plain JavaScript files. There is no JavaScript build step and no cloud
service: Bootstrap, HTMX, Chart.js, the Inter font and the Lucide icons are saved in
`static/vendor/`.

```mermaid
flowchart LR
    Browser["Browser<br/>(employee, manager, payroll, HR)"]
    subgraph App["Django app (one computer)"]
        MW["Middleware<br/>login, lockout, password change"]
        Views["Views<br/>apps/*/views"]
        Services["Services<br/>apps/*/services"]
        Templates["Templates + HTMX<br/>apps/*/templates, templates/"]
    end
    Main[("timesheet<br/>main database")]
    Pay[("timesheet_payroll<br/>payroll database")]
    Browser -- "HTTP" --> MW --> Views --> Services
    Views --> Templates --> Browser
    Services --> Main
    Services -- "payroll app only<br/>(router)" --> Pay
```

## The apps

Every app lives in `apps/` and is imported as `apps.<app>`; its **label** is the short name
(`directory`, `timesheets`, …), which is what table names, migrations and audit rows use
([D-174](decisions/D-174-refactor-r2-own-apps-everything-in-apps.md)).

| App | What it owns | Key places |
|---|---|---|
| `directory` | Employees, teams, login accounts (`User`), sign-up, the permission rules, the employee admin and CSV import/export, the demo seed, backup and restore of both databases, the app logins' rights | `services/permissions.py`, `services/accounts.py`, `services/importer.py`, `services/directory_admin.py`, `services/demo/` |
| `timesheets` | Weeks, time entries, the weekly grid, change requests, period approvals | `services/calendar.py`, `services/validation.py`, `services/weeks.py`, `services/changes.py`, `services/approvals.py`, `services/pending.py`, `grid.py`, `views/` |
| `projects` | Projects (the company's codes), tasks, allowed tasks per project, budgets, the project search, adding a missing project or task, HR's review and merge | `services/codes.py`, `services/projects.py`, `services/tasks.py`, `services/project_admin.py`, `services/added_projects.py`, `services/review.py`, `services/merge.py` |
| `compensation` | Employee pay records, the Pay pages and Pay CSV, who may see pay and costs | `services/pay.py`, `services/pay_import.py`, `services/access.py`, `admin.py` |
| `payroll` | The payroll database: week records, adjustments, registers; publishing, export, sync | `routers.py`, `services/publish.py`, `services/hours.py`, `services/adjustments.py`, `services/register/`, `services/export.py`, `services/sync.py` |
| `audit` | The audit log (who did what, before/after) | `services/log.py` |
| `analytics` | Personal Dashboard and Team pages (no tables) | `services/metrics.py`, `services/team.py` |
| `reports` | Reports → Project hours and Project budget, with Excel/CSV downloads (no tables) | `services/project_report/`, `services/project_costs.py`, `services/report_files.py`, `services/cost_files.py` |
| `notifications` | Email: the nine emails and their templates, the email log, the Friday reminder, the mail-safety rules | `services/events.py`, `services/send.py`, `services/messages.py`, `services/reminders.py`, `services/safety.py`, `services/switch.py`, `checks.py` |

```mermaid
flowchart TD
    reports --> analytics
    reports --> compensation
    reports --> timesheets
    analytics --> timesheets
    analytics -- "split_hours" --> payroll
    payroll --> timesheets
    timesheets --> projects
    projects -- "TimeEntry: is a project in use?" --> timesheets
    timesheets -. "after-commit hooks only" .-> payroll
    timesheets -. "email hooks only" .-> notifications
    notifications --> timesheets
    notifications --> directory
    timesheets --> directory
    payroll --> directory
    compensation --> directory
    directory -- "Pay page in the employee admin" --> compensation
    audit["audit (used by every app)"]
```

An arrow means "imports from"; the main ones are shown. Every app writes audit rows through
`apps/audit/services/log.py`, and the demo seed (`apps/directory/services/demo/`) uses every app.
`timesheets` calls payroll only through two hooks (`publish_after_commit`,
`supersede_after_commit`, imported inside the functions that use them) so that payroll depends on
timesheets and not the other way round; it calls notifications the same way, through
`approvals.notifications()`. Site-wide pieces stay outside the apps:
`config/` (settings, URLs), `templates/` (base page, error pages, login, shared includes) and
`static/` (`css/theme.css` and the vendored libraries).

## Two databases and the router

Approved hours are copied to a **separate payroll database**, so payroll can be backed up, handed
over or moved on its own (FR-11, [D-65](decisions/D-065-two-databases-fixed-order.md)).

```mermaid
flowchart LR
    subgraph default["timesheet (alias: default)"]
        d1[directory · timesheets · projects<br/>audit · notifications<br/>axes · auth · sessions]
    end
    subgraph payroll["timesheet_payroll (alias: payroll)"]
        p1[PayrollWeek · PayrollAdjustment<br/>PayrollRegister · PayrollRegisterLine<br/>PayRecord pay history]
    end
    R{{"apps/payroll/routers.py<br/>PayrollRouter"}}
    R -- "labels 'payroll', 'compensation'" --> payroll
    R -- "every other app" --> default
```

- `config/settings/base.py` defines both databases and `DATABASE_ROUTERS = ["apps.payroll.routers.PayrollRouter"]`.
- The router sends every read, write and migration of the `payroll` and `compensation` (pay)
  apps to the payroll database, keeps every other app out of it, and refuses relations between
  the two ([D-207](decisions/D-207-change-17-pay-in-the-payroll-database.md)).
- Payroll records hold **plain copies** (employee code, name, team, hours …) and pay records the
  employee's number, never foreign keys: Django cannot link across databases. A pay change and
  its audit row are written in one step across both (`locks.both_databases`).
- Migrate both: `make migrate` (= `migrate` + `migrate --database=payroll`, as the owners).

**PostgreSQL only** ([D-188](decisions/D-188-refactor-r4b-postgresql-support.md), [D-206](decisions/D-206-change-17-postgresql-only.md)). `config/settings/databases.py` reads four
addresses: `DATABASE_URL` and `PAYROLL_DATABASE_URL` (the **app logins**, which the app runs
with) and `DATABASE_OWNER_URL` and `PAYROLL_DATABASE_OWNER_URL` (the **owners**, used with
`TIMESHEET_DB_LOGIN=owner` by migrations, backups and the tests). With none set, the Docker
database on 127.0.0.1:5433 with `docker.env.example`'s logins; `tasks.py database` starts it.
- **Least privilege** ([D-208](decisions/D-208-change-17-owner-and-app-logins.md)): after every migrate `apps/directory/services/db_logins.py`
  gives each app login rows only — and in `audit_auditlog`, `audit_payview` and
  `compensation_payrecord` only reading and adding; `migrate` refuses the app login. The unit
  and integration tests run with the app login's rights (`SET LOCAL ROLE`, tests/conftest.py).
- **Sort order:** both databases are created in "C" order, as Python sorts:
  `CREATE DATABASE timesheet TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C';` (and the same for
  `timesheet_payroll`). `migrate` warns (`directory.W002`) when a database sorts differently.
- **One writer at a time for payroll and pay:** `apps/payroll/services/locks.py` →
  `one_writer()` is the first line of every payroll transaction.
- **One change at a time per person:** `approvals.lock_person(employee)` is taken first by
  save, submit, edits, unlock, approve and reject, so they can't deadlock.
- **Stated order:** rows without a start time first (`TimeEntry.BY_START_TIME`); name orderings
  end with a unique key.
- **Stricter input:** a NUL character in a request is refused (400); the CSV import checks
  lengths; the audit log's entity id is 254 wide.
- **Backup and restore** of both databases together: `make backup` / `make restore`
  (`apps/directory/services/backups.py`, [D-209](decisions/D-209-change-17-backup-and-restore-of-both-databases.md)).

## How a request is handled

```mermaid
sequenceDiagram
    participant B as Browser
    participant M as Middleware
    participant U as URLs (config/urls.py → apps/*/urls.py)
    participant V as View (thin)
    participant P as permissions / access
    participant S as Service (rules)
    participant D as Database(s)
    B->>M: GET /timesheets/2026-10-18/
    M->>M: session, CSRF, LoginRequired, password-change check, axes lockout
    M->>U: authenticated request
    U->>V: timesheet_week(request, week)
    V->>P: may this person see/edit this week?
    P-->>V: yes (or 403 PermissionDenied)
    V->>S: load the week, build the grid, validate on save
    S->>D: reads / writes (one transaction)
    S-->>V: result
    V-->>B: HTML page (or an HTMX fragment)
```

- **Middleware** (`config/settings/base.py`): security, sessions, common, CSRF,
  `NoNulCharactersMiddleware` ([D-188](decisions/D-188-refactor-r4b-postgresql-support.md)), authentication, `SessionTimeoutMiddleware`
  (ends idle and long logins, [D-200](decisions/D-200-change-16-a-login-ends-by-itself.md)), `NoStoreMiddleware` (every answer to a
  logged-in person says "do not store", [D-192](decisions/D-192-refactor-r4c-browsers-keep-no-copy-of-a-logged-in-page.md)), `LoginRequiredMiddleware` (every page needs a login except those marked
  `@login_not_required`: login, sign-up and the reset pages), messages, `PasswordChangeRequiredMiddleware`
  (after an HR password reset, [D-91](decisions/D-091-password-reset-by-hr.md)), clickjacking, and django-axes last (the lockout
  rules are `apps/directory/services/lockout.py`, [D-201](decisions/D-201-change-16-lockout-by-place-and-known-browsers.md)).
- **Error log:** a server error is written to the console with its traceback and no data,
  DEBUG on or off (`apps/directory/logs.py`, [D-195](decisions/D-195-refactor-r4c-server-errors-are-logged-without-data.md)).
- **HTMX** sends small requests for the grid (an empty row, a row action, the live day summary,
  the project search list); the server returns HTML fragments, never JSON for pages.
- **Static files** are served by `config/urls.py` also with `DEBUG` off (fine for one machine,
  [D-96](decisions/D-096-debug-off-for-daily-use.md)), with `Cache-Control: no-cache` so a new version is never mixed with old JS ([D-131](decisions/D-131-static-files-are-revalidated-on-every-page.md)).

## The services pattern

Business rules are plain, tested Python functions in each app's `services/` package — never in
views or templates ([D-04](decisions/D-004-every-app-uses-a-services-package.md)). Views stay thin: read the request, check permissions, call
a service, render. One rule lives in one place; for example:

| Rule | One place |
|---|---|
| Weeks, deadlines, pay periods, employment days | `apps/timesheets/services/calendar.py` (`week_start_for`, `deadline_for`, `effective_status`, `pay_period_for`, `expected_minutes_for`) |
| What a valid week is | `apps/timesheets/services/validation.py` (`validate_entries`) with `apps/projects/services/tasks.py` (`task_problem`) |
| Saving a week, Edit directly, the Approvals edit | `apps/timesheets/services/weeks.py` (`save_week`; `autosave_week` is the grid saving itself — the same function, never a submit, [D-181](decisions/D-181-change-15-autosave-on-the-weekly-grid.md)), `apps/timesheets/services/changes.py` (`edit_directly`, `edit_for_approval`) |
| Approve / reject / unlock — the only code that moves a week to or from APPROVED | `apps/timesheets/services/approvals.py` ([D-10](decisions/D-010-periodapproval-is-the-source-of-truth.md)) |
| Who may see / approve / edit whom | `apps/directory/services/permissions.py`; pay and costs: `apps/compensation/services/access.py` |
| Regular / overtime / leave split | `apps/payroll/services/hours.py` (`split_hours`) |
| Payroll publish / supersede / adjustments / registers | `apps/payroll/services/publish.py`, `adjustments.py`, `register/` |
| Project codes and project search | `apps/projects/services/codes.py` (every typed code), `apps/projects/services/projects.py` (`search_projects`) |
| A missing project, review and merge | `apps/projects/services/added_projects.py`, `review.py`, `merge.py` (shared: `adding.py`) |
| A missing task, review, make available everywhere, merge | `apps/projects/services/added_tasks.py`, `review.py`, `merge.py` (shared: `adding.py`) |
| Task codes, labels and the task a form posts | `apps/projects/services/codes.py` (`codes.TASKS`), `apps/projects/services/tasks.py` (`charge_code`, `row_name`, `task_reader`) |
| Pay in force and labour cost | `apps/compensation/services/pay.py` (`record_on`, `labour_cost`) |
| Report numbers | `apps/reports/services/project_report/` (hours) and `apps/reports/services/project_costs.py` (money) |
| Audit rows | `apps/audit/services/log.py` (`record`, `build`) |
| The command palette's results | `apps/directory/services/palette.py` (`search`) — built only on `permissions.py`, `navigation.sidebar`, `weeks.my_weeks`, `projects.search_projects`; it finds, it never grants ([D-185](decisions/D-185-change-15-command-palette.md)) |
| Grid row actions: change, delete, copy last week's rows, fill across | `apps/timesheets/services/grid_rows.py` — the week as typed only; `validate_entries` decides a clash |
| Sidebar groups and items; Approvals count tiles and filter tabs; "Waiting for you" | `apps/directory/services/navigation.py` (`sidebar`); `apps/timesheets/services/approvals.py` (`list_summary`, `PeriodRow.filters`); `apps/timesheets/services/pending.py` (`waiting_for`) — views of existing data, never a permission ([D-177](decisions/D-177-change-14-week-tiles-approvals-counts-waiting-for-you.md)) |
| Emails: who gets what, once, after commit, never off this Mac | `apps/notifications/services/` (`events.py`, `send.py`, `messages.py`, `reminders.py`, `safety.py`); the approver(s): `permissions.approvers_for` |

Every manager, admin and payroll action writes an `AuditLog` row; actions by the app itself use
`system_actor` instead of `actor` ([D-14](decisions/D-014-auditlog-actor-becomes-nullable-plus-a-new.md)). Large services are packages whose `__init__.py`
re-exports their public names ([D-173](decisions/D-173-refactor-r1-the-code-layout.md)).

### Every core function

The full list of business-rule functions and where they live (numbered as in the original
specification).

| # | Function | Location |
|---|---|---|
| 1 | `week_start_for(d)` → Sunday of that Sunday→Saturday week (D-111); `week_days` Sun…Sat; `working_days` Mon–Fri (D-114) | `apps/timesheets/services/calendar.py` |
| 2 | `deadline_for(week_start, tz)` → Saturday 12:00 company time, the week's last day (D-112) | same |
| 3 | `effective_status(timesheet, now)` → DRAFT becomes LOCKED after deadline; REOPENED becomes LOCKED after `reopen_until` (D-08, D-21) | same |
| 4 | `pay_period_for(d, anchor)` → `(period_start, week1, week2)`; 14 days from a Sunday anchor, `ValueError` for any other day (D-113) | same |
| 5 | `expected_minutes_for(employee, week_start)` → `expected_weekly_minutes × active weekdays (Mon–Fri, within hire_date…end_date) / 5`; 0 for weeks fully outside employment (D-19) | same |
| 6 | `reporting_tree(employee)` → all reports, cycle-safe; built in memory from one `(id, manager_id)` query (D-86); `team_scope(viewer, scope)` → whole tree (everyone for admins) or direct reports, never the viewer (D-81) | `apps/directory/services/permissions.py` |
| 7 | `can_view`, `can_approve`, `can_edit`, `can_access_payroll` — `can_approve` = direct manager, or Admin for employees with no manager, never self (D-11); payroll flag grants nothing beyond `/payroll/` (D-12) | same |
| 8 | `sync_account(employee)` → copies is_admin → is_staff/is_superuser, status → is_active, email (lower-cased) → User (D-13, D-20) | `apps/directory/services/accounts.py` |
| 9 | `validate_entries(...)` → reason optional, ≤ 255 (D-36, D-128); work and Break rows: start/end in 15-min steps, end after start, same day (D-37), no overlaps (D-38); leave: hours only (D-40); dates in week and within hire_date…end_date (D-19); PROJECT ⇔ active project and an active task the project allows, other categories no task (D-151), Break never a project (D-18, D-39); work + Break + leave ≤ 24 h/day (D-42) | `apps/timesheets/services/validation.py` |
| 10 | `approve_period`, `reject_period`, `reset_approval`, `unlock_week` — the **only** code that moves a week to/from APPROVED, in one transaction with PeriodApproval (D-06, D-07, D-10); `unlock_week` and `reject_period` set `reopen_until` per D-21 | `apps/timesheets/services/approvals.py` |
| 11 | `check_eligibility(employee)`, `create_account`; `links.issue` / `find_valid` / `use` / `revoke` (one-time links); `invitations.invite` / `accept`; `password_reset.request_reset` / `set_password`; `sessions.left`; `lockout.locked`; `client_address` (Change 16, D-197 – D-201) | `apps/directory/services/` |
| 11a | `uploads.read_file` (CSV / Excel → rows), `data_import.check` / `confirm`, `team_import.import_teams`, `importer.import_employees`, `project_import.import_projects`, `pay_import.import_pay` (D-203); `demo/guard.check_demo_allowed` (D-204) | `apps/directory/services/`, `apps/projects/services/`, `apps/compensation/services/` |
| 11b | The company's own employee file: `uploads.read_sheet` (every column), `column_matching.propose` / `problems` / `apply` / `save` (the saved `ImportMatching`), `file_values.split_name` / `to_date` / `column_order` (D-210); roles never from a file, `accounts.make_first_admin`, `permissions.can_import` (D-211); `rules.ending_problems` shared with Deactivate (D-212) | `apps/directory/services/`, `apps/directory/import_pages.py` |
| 11e | Admin → Data uploads (Change 22): `import_pages.import_page` (the one flow: `upload_history.start` → `column_matching.recognised` / `propose` / `apply` with a `Spec` per kind → `data_import.check` (run, `upload_warnings.measure` before and after, undo; returns the result and the warnings) → `data_import.confirm` (refused with warnings unless ticked)); `downloads.current_data` with each import's `current_rows()`; `upload_history.refused` / `checked` / `imported` / `kept_file` / `remove_expired`; `task_import.import_tasks` with `file_lookup.Lookup` (shared with the projects file); `guide.render` / `problems` (D-228 – D-234) | `apps/directory/import_pages.py`, `apps/directory/upload_pages.py`, `apps/directory/services/`, `apps/projects/services/task_import.py`, `file_lookup.py` |
| 11d | Logins: `self_signup.request_login` ("Create your login", D-215), `link_requests.allowed` / `at_least_the_usual_time` (shared with `password_reset`), `links.issue` / `use` (kinds INVITATION, RESET, LOGIN), `invitations.accept` → `signup.create_account` (→ `events.role_login_created`, D-216) | `apps/directory/services/`, `apps/notifications/services/` |
| 11c | Hours after the last working day: `calendar.after_last_day`, `TimeEntry.objects.counted()` / `after_last_day()` in every total; `validation.keep_after_last_day` on every save; `last_day.moved` (audit + `publish.republish_after_commit` with `recheck_from`); `last_day.after_last_day` for HR (D-213) | `apps/timesheets/`, `apps/payroll/services/publish.py`, `apps/payroll/services/sync.py` |
| 12 | `split_hours(entries, expected)` → regular / overtime / PTO / sick / holiday; Break time is excluded from regular hours and overtime (D-45) | `apps/payroll/services/hours.py` |
| 13 | `publish_period(approval, …)` (idempotent, D-66; settles corrected versions of once-exported weeks and creates their adjustments, D-118–D-121), `supersede_week(...)`; run after the main commit by the timesheet hooks (D-65); `sync_payroll(at)` (also creates missing adjustments, D-125) | `apps/payroll/services/publish.py`, `apps/payroll/services/adjustments.py`, `apps/payroll/services/sync.py` |
| 14 | `export_period(...)` (whole period: CURRENT weeks + CURRENT adjustments, batch `EXP-0001`…, D-68, D-123), `batch_csv(...)` (WEEK and ADJUSTMENT rows; text cells spreadsheet-safe), `mark_paid(...)` (per batch, both kinds, D-69), `corrections()` (with adjustments, D-124), `carry_period(...)` (D-121) | `apps/payroll/services/export.py`, `apps/payroll/services/adjustments.py` |
| 15 | Dashboard and team metrics (on-time rate, overtime, hours by project, missed weeks): `dashboard_for`, `punctuality`, `overtime`, `hours_by_project`, `hours_by_task`, `hours_by_charge_code` ("Task not recorded" as its own line, D-153), `hours_by_category`, `approval_outcomes` — built on `week_state`, `summarize` and `split_hours` (D-74–D-79) | `apps/analytics/services/metrics.py` |
| 16 | `summarize(entries, employee, week_start)` → per day and week: Hours worked (work rows only), Break, Leave, expected, first start, last end (D-41) | `apps/timesheets/services/summary.py` |
| 17 | `approval_deadline_for(period_start)` → `APPROVAL_DEADLINE_DAYS` after the period's last day at `APPROVAL_DEADLINE_TIME`, company time (default Monday 12:00, D-133); `must_be_approved(employees, period_start)` → the one "who must be approved" rule, used per manager by `period_rows` and company-wide by `company_period_rows` (D-54, D-134) | `apps/timesheets/services/calendar.py`, `apps/timesheets/services/approvals.py` |
| 18 | `period_state(period_start, now)` → OPEN / READY (live) or FINALIZED / PAID (saved), approved x of y, why it isn't ready (D-132, D-133); `period_items` + `build_lines` → the register's lines from the PayrollWeek and PayrollAdjustment records only — the same code for the preview and for finalizing (D-134, D-136); `finalize(...)` (one batch, frozen lines, audit, D-135); `mark_paid(...)`; `register_csv(...)`; `build_registers(...)` for earlier exports (D-137); `closed_periods()` / `carry_period(...)` (D-136) | `apps/payroll/services/register/` (state, table, actions, backfill), `apps/payroll/services/adjustments.py` |
| 19 | `decision_blockers(row)` → the one rule for Approve / Reject (required weeks SUBMITTED or LOCKED; a REOPENED week waits; open change request blocks, D-139); `edit_blockers`, `unsubmitted_notes`, `pending_by_manager(period_start, now)` (D-143) in `apps/timesheets/services/approvals.py`; `edit_for_approval(viewer, employee, week_start, entries, now)` — the approver's edit from Approvals, status and submission time untouched (D-140) | `apps/timesheets/services/approvals.py` (`pending_by_manager`: `apps/timesheets/services/pending.py`), `apps/timesheets/services/changes.py` |
| 20 | `charge_code(project, task)` → "I-4711-DEV" (project code alone without a task, D-150; "Code pending" without a code, D-220); `task_label`, `TASK_NOT_RECORDED`; `task_problem(project, task)` → the one task rule used by `validate_entries` and "+ Add row" / ⋮ (D-151); `task_choices()` → each active project's allowed active tasks for the grid dialogs (D-152). Admin: `save_task` and `set_project_tasks` (audited, D-148, D-149) | `apps/projects/services/tasks.py`, `apps/projects/services/project_admin.py` |
| 21 | `codes.normalize` / `format_problem` / `code_problem` / `clean_code` — the only reading of a typed project code (the company's, capitals without spaces, `PROJECT_CODE_PATTERN`, unique; empty = Code pending), `codes.audit_id`; `Project.BY_CODE` / `sort_key` (by code, Code pending last) (D-217, D-220); `search_projects(text)` — the one project-search rule (code or name, partial, any case, active only, never merged, by code); `recent_projects(employee, week_start)` and `project_options(text, employee, week_start)` — what the search box lists (D-157, D-158) | `apps/projects/services/codes.py`, `apps/projects/services/projects.py` |
| 21a | `added_projects.add_choices` ("Add project with code X", "Other", the daily-limit note), `similar_projects`, `limit_problem`, `add_project` (audited, standard tasks, `events.project_added`) — a missing project from a week grid via `POST /projects/add/` (D-218); `review.projects_to_review` / `mark_reviewed`, `merge.plan` / `merge` / `merge_problem` / `current_projects` (D-219); `project_import.import_projects` with the company's codes (D-221) | `apps/projects/services/added_projects.py`, `review.py`, `merge.py`, `project_import.py`, `apps/projects/views.py`, `apps/projects/admin.py` |
| 21b | `codes.TASKS` (the project code rules for tasks: `TASK_CODE_PATTERN`, unique, empty = Code pending; check `projects.E002`), `Task.BY_ORDER` / `sort_key` / `code_label` / `reference`, `tasks.standard_tasks` (what a new project starts with, D-223); `tasks.charge_code` ("Code pending" when the project or the task has no code), `tasks.row_name` (how messages name a row), `tasks.task_choices` and `tasks.task_reader` (a task is known by its id; a code from an older page is still read; a merged task gives its target, D-226); `added_tasks.tasks_for` / `task_choices_for` / `add_task` / `use_task` / `similar_tasks` / `limit_problem` via `GET /projects/tasks/` and `GET, POST /projects/tasks/add/` (D-224); `adding.py` — what adding a project and a task share (similar names, the daily limit, the checks of what is typed); `review.tasks_to_review` / `mark_reviewed` / `make_available_everywhere`, `merge.task_plan` / `merge_task` / `task_merge_problem` (D-225) | `apps/projects/services/codes.py`, `tasks.py`, `added_tasks.py`, `adding.py`, `review.py`, `merge.py` |
| 22 | `project_report(viewer, params, now)` → the one ProjectReport the page, the Excel and the CSV use (D-160–D-164): `read_filters` (period → whole Sunday–Saturday weeks with calendar.py, projects, Hours, scope, group), `report_people` (own hours, or the viewer + tree / direct reports / one manager's group via `manager_map` / `reporting_tree_ids`; 403 outside), `build_report` (project hours, non-project time, total time, by project / task / project × task / week / team / manager with roll-up, By employee with 0.00 notes, the Detail); `report_files.workbook` / `detail_csv` / `file_name` / `audit_download` (layout only; `safe_cell`) | `apps/reports/services/project_report/` (constants, filters, scope, rows, aggregate, queries), `apps/reports/services/report_files.py` |
| 23 | `suggested_hourly(salary)` (÷ 2,080, half-up to cents), `labour_cost(minutes, rate)` (hours × rate, cents), `rate_index(ids)` / `record_on(records, day)` (the pay in force: latest effective_from ≤ day, newest for a tie), `check_pay`, `add_pay` (audited) — the only pay rules (D-166); `pay_import.export_pay` / `import_pay` (D-167) | `apps/compensation/services/pay.py`, `apps/compensation/services/pay_import.py` |
| 24 | `project_costs(viewer, params, now)` → the one CostReport the Project budget page, the costs Excel and CSV use: the Project hours report with Approved only (`everyone` for payroll and admins), each Project-work entry priced, per-project budget figures from the whole project's approved cost since costs_from, breakdowns, Rate missing; `budget_status(budget, cost)` with BUDGET_AT_RISK_PERCENT / BUDGET_OVER_PERCENT; `cost_files.workbook` / `detail_csv` (layout only) | `apps/reports/services/project_costs.py`, `apps/reports/services/cost_files.py` |
| 25 | `events.*` (one hook per action: `week_submitted`, `period_approved`, `period_rejected`, `week_unlocked`, `change_request_raised`, `week_edited`) → `send.queue` (after commit, only while `switch.enabled()`); `send.deliver(email)` → SENT / SKIPPED / FAILED / already sent, at most once per key; `messages.*_emails(audit_pk)` (recipients, subject, text + HTML); `reminders.candidates` / `send_reminders`; `safety.recipient_problem` / `transport_problem`; `permissions.approvers_for` (D-175) | `apps/notifications/services/`, `apps/directory/services/permissions.py` |

## Permissions

Roles **add up** ([D-12](decisions/D-012-roles-add-up.md)); everything is checked on the server for every page, filter and
download — hiding a menu item is never the only protection.

| Who | How they get it | What they can see and do |
|---|---|---|
| Everyone | an ACTIVE employee with an account | own timesheets, change requests, Dashboard, Reports → Project hours (own hours) |
| Manager | automatic: anyone with at least one report | + Team pages for their whole reporting tree (direct + indirect); Approvals for their **direct** reports only; Change-request inbox; Project hours and Project budget for their tree |
| Payroll | `is_payroll` flag | + Payroll pages and Project budget for everyone (view only); nothing else about other people |
| Admin (HR) | `is_admin` flag | + Django Admin (employees, teams, projects, tasks, budgets, **pay**), everyone's Team and reports; approves people with no manager |

- **Nobody approves their own timesheet** ([D-11](decisions/D-011-nobody-can-ever-approve-their-own-timesheet.md)); the CEO is approved by HR.
- `User.is_staff` / `is_superuser` follow `is_admin`, and `User.is_active` follows the employee's
  status, on every save ([D-13](decisions/D-013-keep-user-is-staff-and-is-superuser.md)).
- Pay (salaries, pay history, the Pay CSV) is **admins only** ([D-167](decisions/D-167-only-admins-see-or-change-pay.md)); managers see their
  tree's hourly rates and costs on Project budget, never salaries ([D-170](decisions/D-170-reports-project-budget-who-sees-what.md)).
- Helpers: `can_view`, `can_approve`, `can_edit`, `can_access_payroll`, `team_scope`, `menu_for`
  in `apps/directory/services/permissions.py`; `can_manage_pay`, `can_see_costs`,
  `can_see_everyones_costs` in `apps/compensation/services/access.py`.

## Timesheet status flow

A week (Sunday → Saturday, identified by its Sunday) has one status. DRAFT and REOPENED weeks turn
LOCKED **when read** after their deadline — no background job ([D-08](decisions/D-008-when-a-reopen-window-unlock-or-reject.md)).

```mermaid
stateDiagram-v2
    [*] --> DRAFT: employee saves
    [*] --> LOCKED: Saturday 12:00 passes, nothing saved (shown as missed)
    DRAFT --> SUBMITTED: employee submits
    DRAFT --> LOCKED: Saturday 12:00 passes
    SUBMITTED --> APPROVED: manager approves the period
    LOCKED --> APPROVED: manager approves (after a confirmation)
    SUBMITTED --> REOPENED: manager rejects the period, or a change request is unlocked
    LOCKED --> REOPENED: unlocked (Approvals page or change request), or the period rejected
    APPROVED --> REOPENED: change request unlocked
    SUBMITTED --> SUBMITTED: change request, Edit directly
    LOCKED --> SUBMITTED: change request, Edit directly
    APPROVED --> SUBMITTED: change request, Edit directly
    REOPENED --> SUBMITTED: employee resubmits
    REOPENED --> LOCKED: reopen_until passes
```

When an APPROVED week is unlocked or edited directly, its period goes back to PENDING and every
approved week of that period returns to SUBMITTED (`reset_approval` in
`apps/timesheets/services/approvals.py`). An edit from the Approvals page changes the entries but
not the status, and never sets `submitted_at` (D-140).

- **Deadline:** Saturday 12:00 company time (`COMPANY_TZ`), the week's last day ([D-112](decisions/D-112-the-deadline-stays-saturday-12-00-noon.md)).
- **Reopen window:** `reopen_until` = the later of +48 hours and the week's Saturday 12:00 ([D-21](decisions/D-021-reopen-window.md)).
- **Approvals** are per two-week **pay period** counted from the Sunday `PAY_PERIOD_ANCHOR`;
  a period can be decided once its required weeks are submitted **or locked** (a locked week is
  approved with what was entered, after a confirmation, and still counts as missed) ([D-139](decisions/D-139-managers-decide-every-required-person.md)–[D-141](decisions/D-141-not-submitted-by-employee.md)).
- Editing a week in an approved period sets the approval back to PENDING in the same
  transaction and supersedes its payroll record ([D-10](decisions/D-010-periodapproval-is-the-source-of-truth.md)).

## Payroll: append-only by design

Payroll records are never edited or deleted: a change is a new record, so what was paid can
always be traced ([D-15](decisions/D-015-append-only-means-snapshot-and-hours-fields.md), [D-67](decisions/D-067-append-only-d-15-enforced-in-code.md)).

```mermaid
flowchart TD
    A["Manager approves a period<br/>(main database transaction)"] -- "after commit" --> P["publish_period<br/>one PayrollWeek per week (CURRENT)"]
    P --> R["Register: OPEN → READY<br/>(everyone approved, D-142)"]
    R -- "Finalize & export" --> F["FINALIZED<br/>one batch EXP-xxxx, frozen lines"]
    F -- "Mark as paid" --> PD["PAID"]
    C["A week changes later<br/>(change request)"] -- "after commit" --> S["supersede: old record SUPERSEDED"]
    S -- "re-approval" --> V["new version"]
    V -- "never exported before" --> P
    V -- "was in a finalized register" --> SE["SETTLED + PayrollAdjustment<br/>(the difference, ±)"]
    SE --> N["carried to the next register<br/>that isn't finalized"]
```

- **Frozen fields:** a record's snapshot and hours never change; only the lifecycle fields move,
  and only forward (CURRENT → EXPORTED → PAID; → SUPERSEDED; CURRENT → SETTLED). The models'
  `save()`, `delete()` and their QuerySets refuse anything else (`AppendOnlyError`).
- **After commit:** payroll is written only after the main transaction commits
  (`transaction.on_commit` in `apps/payroll/services/publish.py`), so a failed approval never
  leaves payroll rows behind. `publish_period` is **idempotent**; `sync_payroll` re-checks every
  approved period and fills anything missing ([D-66](decisions/D-066-a-payroll-record-belongs-to-one-approval.md), [D-125](decisions/D-125-audit-and-sync.md)).
- **Registers** (Change 8–9): one per pay period; READY only when everyone who must be approved
  is approved; **Finalize & export** saves it once as one batch; **Mark as paid** closes it
  ([D-132](decisions/D-132-pay-period-register.md)–[D-138](decisions/D-138-pages.md), [D-142](decisions/D-142-the-register-waits-for-everyone.md)).
- **Adjustments** (Change 4): the difference between a paid week and its corrected version,
  carried forward ([D-118](decisions/D-118-settled-weeks.md)–[D-126](decisions/D-126-seed.md)).
- Pay amounts (salaries, rates) are **not** payroll records: they live in `compensation` and are
  used only for project costs ([D-169](decisions/D-169-cost-rules.md)).

## Notifications (email)

Nine emails tell people what happened: the Friday reminder, Submitted, Team member submitted,
Edited and resubmitted, Approved, Rejected, Unlocked, Change request raised and Edited by your
manager (FR-14, [D-175](decisions/D-175-change-13-email-notifications-local-only.md)). The timesheet services decide; email follows — the same
shape as payroll:

```mermaid
sequenceDiagram
    participant S as timesheets service<br/>(e.g. approve_period)
    participant DB as main database
    participant E as notifications<br/>events · send · messages
    participant M as mail backend<br/>(Terminal or Mailpit)
    S->>DB: save the action + its audit row (one transaction)
    S->>E: hook: queue the email (transaction.on_commit)
    DB-->>E: committed (a rollback drops the queued email)
    E->>DB: read the audit row; EmailLog row per recipient (unique key)
    alt key already sent
        E-->>E: skip (never twice)
    else not a company address / inactive / no login
        E->>DB: SKIPPED + why
    else
        E->>M: send (text + HTML, 5 s timeout)
        E->>DB: SENT, or FAILED + the error (the action stands)
    end
```

- **Switches:** `NOTIFICATIONS_ENABLED` (off by default); `switch.suppressed()` around
  `seed_demo`, `import_employees`, `sync_payroll` and `build_registers`; tests run with mail off
  unless they use the `mail_on` fixture.
- **Never off this Mac:** while `EMAIL_LOCAL_ONLY` is on (local and test settings) only the
  console, test, file and dummy backends or SMTP on `localhost` / `127.0.0.1` (Mailpit) are
  allowed; anything else stops the app (system check `notifications.E001`) and is refused again
  at send time, unless `EMAIL_ALLOW_EXTERNAL=True`.
- **The reminder** is `manage.py send_timesheet_reminders` (also Admin → Email logs → Send
  reminders now), run on Fridays by `scripts/launchd/com.timesheet.reminders.plist`; each run is
  audited (action NOTIFY).

## Data model

Main database (`timesheet`):

| App | Model | Notes |
|---|---|---|
| directory | `Team` | name, department |
| directory | `Employee` | the directory: code, email, names, job title, team, manager (self-link), location, hire/end dates, status, expected weekly minutes, `is_admin`, `is_payroll` |
| directory | `User` | login account (custom, email login, `AUTH_USER_MODEL = "directory.User"`), one per employee ([D-02](decisions/D-002-custom-usermanager-with-email-login.md)) |
| projects | `Task`, `Project` | I-code, name, active, allowed tasks (many-to-many), budget, costs-from date; tables still `timesheets_task`, `timesheets_project`, `timesheets_project_tasks` ([D-174](decisions/D-174-refactor-r2-own-apps-everything-in-apps.md)) |
| timesheets | `Timesheet` | one per employee per week: status, submitted_at, is_late, reopen_until, manager note |
| timesheets | `TimeEntry` | date, category, project + task (Project work only), start/end times (work and Break), minutes, reason |
| timesheets | `PeriodApproval` | one per employee per pay period: PENDING / APPROVED / REJECTED, approver, comment |
| timesheets | `ChangeRequest` | a request to change a week: OPEN / REJECTED / UNLOCKED / EDITED |
| audit | `AuditLog` | action, entity, actor or system actor, before/after, linked change request |
| audit | `PayView` | who viewed pay, costs or payroll hours: viewer, time, what, whose; append-only, never an amount ([D-202](decisions/D-202-change-16-who-viewed-pay.md)) |
| notifications | `EmailLog` | one row per email per recipient: kind, unique key, recipient, subject, related week / pay period / change request, status QUEUED / SENT / SKIPPED / FAILED, error, created and sent times ([D-175](decisions/D-175-change-13-email-notifications-local-only.md)) |

Payroll database (`timesheet_payroll`): `PayrollWeek` (one live record per employee and week;
versions), `PayrollAdjustment`, `PayrollRegister` and `PayrollRegisterLine` — all append-only —
and `PayRecord` (app compensation, table `compensation_payrecord`): pay history, append-only,
SALARIED or HOURLY, salary, hourly rate, effective from, the employee by number
([D-166](decisions/D-166-employee-pay-is-history.md), [D-207](decisions/D-207-change-17-pay-in-the-payroll-database.md)). The audit rows of pay changes, in the main database, hold the pay record
numbers, never an amount.

Durations are whole **minutes** (shown as hours with 2 decimals); work dates are `DateField`;
moments are stored in UTC and shown in company time; money is `Decimal`, never float.

## Pages

| Address | Who | What |
|---|---|---|
| `/login/`, `/logout/`, `/signup/` (+ `<link>/`), `/password/forgot/`, `/password/new/` (+ `<link>/`) | everyone | log in; sign up with an invitation; reset a password by email |
| `/session/` | logged in | JSON for `session.js`: how long the login still lasts (D-200) |
| `/` | everyone | Dashboard (own) |
| `/profile/` | everyone | directory details; change password |
| `/styleguide/` | admins | the design system: tokens, icons, components, status badges in light and dark |
| `/timesheets/`, `/timesheets/<week>/` | everyone | own weeks; the weekly grid (Save draft, Submit, Request change) |
| `/requests/` | everyone | own change requests |
| `/team/`, `/team/<code>/`, `/team/<code>/weeks/<week>/` | managers, admins | Team; read-only drill-down |
| `/approvals/`, `/approvals/<period>/<code>/`, `…/weeks/<week>/edit/`, `/approvals/bulk/` | managers, admins | period approvals; edit a submitted or locked week; bulk approve |
| `/approvals/requests/`, `/approvals/requests/<id>/`, `…/edit/` | the request's handler | change-request inbox; reject, unlock, Edit directly |
| `/reports/project-hours/` (+ `excel/`, `csv/`) | everyone (own); managers (tree); admins (all) | Project hours report |
| `/reports/project-budget/` (+ `excel/`, `csv/`) | managers, payroll, admins | Project budget and labour cost |
| `/payroll/`, `/payroll/periods/<period>/` (+ `finalize/`, `paid/`, `register.csv`, `detail.csv`), `/payroll/registers.csv`, `/payroll/pending/` (+ `.csv`), `/payroll/corrections/`, `/payroll/batches/<batch>.csv` | payroll, admins | registers, downloads, who is pending, corrections |
| `/admin/` | admins | Django Admin; projects and tasks under **Projects**; pay on each employee (`/admin/directory/employee/<id>/pay/`); the read-only **Email logs** (`/admin/notifications/emaillog/`, + `send-reminders/`, `preview/`) |

HTMX helpers (not pages): `…/rows/`, `…/totals/`, `…/projects/` under each week editor and the one `/timesheets/<week>/row/` they share,
`/timesheets/<week>/autosave/` (the employee's own open week saving itself, JSON, D-181),
`/search/` (the command palette's results, D-185),
and `/reports/projects/` (the report's project search).

## Settings and configuration

Settings are a package ([D-173](decisions/D-173-refactor-r1-the-code-layout.md)): `config/settings/base.py` (shared; reads `.env`), `local.py`
(the default for `manage.py`, `wsgi.py`, `asgi.py`), `test.py` (pytest) and `production.py`
(a skeleton for a future server with PostgreSQL and HTTPS — **not used yet**). Values come from
`.env` (never committed; template: `.env.example`):

| Setting | Meaning | Default |
|---|---|---|
| `DJANGO_SECRET_KEY` | long random secret; the example value is refused ([D-145](decisions/D-145-the-secret-key-can-t-stay-the.md)) | — (required) |
| `DJANGO_DEBUG` | `True` only while developing ([D-96](decisions/D-096-debug-off-for-daily-use.md)) | `False` |
| `DJANGO_ALLOWED_HOSTS` | host names the app answers to | `127.0.0.1,localhost` |
| `DATABASE_URL`, `PAYROLL_DATABASE_URL` | the two PostgreSQL databases, opened with the app logins; both or none ([D-206](decisions/D-206-change-17-postgresql-only.md)) | not set: the Docker database on 127.0.0.1:`TIMESHEET_DB_PORT` (5433) |
| `DATABASE_OWNER_URL`, `PAYROLL_DATABASE_OWNER_URL` | the owners, for migrations and backups (`TIMESHEET_DB_LOGIN=owner`); without them the app logins build the tables (warning W004, [D-208](decisions/D-208-change-17-owner-and-app-logins.md)) | not set |
| `INVITATION_DAYS`, `PASSWORD_RESET_MINUTES` | how long an invitation and a reset link work | `7`, `60` |
| `SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS` | when a login ends: without activity, and at the latest | `30`, `12` |
| `LOCKOUT_ADDRESS_LIMIT`, `LOCKOUT_ACCOUNT_LIMIT` | wrong passwords in 15 minutes from one network address, and for one account from everywhere, before it locks | `50`, `50` |
| `TRUSTED_PROXY_COUNT` | how many proxies of yours stand in front of the app; 0 ignores `X-Forwarded-For` | `0` |
| `DEMO_ALLOWED` | not from `.env`: on, except in production settings — may `seed_demo` run at all ([D-204](decisions/D-204-change-16-no-demo-company-next-to-real-data.md)) | on |
| `COMPANY_EMAIL_DOMAIN` | accounts and emails only for this domain | `@yourcompany.com` |
| `COMPANY_TZ` | deadlines are computed in this time zone | `America/Chicago` |
| `PAY_PERIOD_ANCHOR` | the Sunday that starts pay period 1; a non-Sunday stops the app ([D-113](decisions/D-113-pay-periods.md)) | `2026-01-04` |
| `APPROVAL_DEADLINE_DAYS`, `APPROVAL_DEADLINE_TIME` | managers approve by this many days after a period ends, at this time ([D-133](decisions/D-133-approval-deadline-and-ready.md)) | `2`, `12:00` (Monday noon) |
| `BUDGET_AT_RISK_PERCENT`, `BUDGET_OVER_PERCENT` | budget status thresholds ([D-169](decisions/D-169-cost-rules.md)) | `80`, `100` |
| `DEMO_PASSWORD` | password of every `seed_demo` account; the example value is refused ([D-146](decisions/D-146-seed-demo-refuses-the-example-demo-password.md)) | — |
| `NOTIFICATIONS_ENABLED` | send the emails at all ([D-175](decisions/D-175-change-13-email-notifications-local-only.md)) | `False` |
| `EMAIL_BACKEND` | where email goes: the Terminal, or `django.core.mail.backends.smtp.EmailBackend` for Mailpit | `django.core.mail.backends.console.EmailBackend` |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_TIMEOUT` | the mail server (only this computer) and how long to wait for it | `localhost`, `1025`, `5` |
| `EMAIL_ALLOW_EXTERNAL` | allow a mail server off this computer — leave `False` | `False` |
| `DEFAULT_FROM_EMAIL`, `SITE_URL` | the sender, and the start of the links in emails | `timesheets@yourcompany.com`, `http://127.0.0.1:8000` |
| `REMINDER_TIME`, `REMINDER_AUDIENCE` | the Friday reminder's time (company time) and who gets it: `unsubmitted` or `all` | `09:00`, `unsubmitted` |

## Docker (local development)

[D-189](decisions/D-189-refactor-r4b-docker-for-local-development.md) · [runbook](runbooks/docker.md)

```mermaid
flowchart LR
    You(["your browser<br/>127.0.0.1 only"])
    subgraph net["web's network"]
        Web["web<br/>Django's own server :8000<br/>image: app (user app)"]
        Mail["mailpit<br/>SMTP localhost:1025<br/>inbox :8025"]
    end
    DB[("db · PostgreSQL 18, C order<br/>timesheet + timesheet_payroll<br/>volume timesheet_pgdata")]
    Tests["tests (only on request)<br/>image: test, python tasks.py test"]
    You -- ":8000" --> Web
    You -- ":8025" --> Mail
    Web -- "mail to localhost" --> Mail
    Web --> DB
    Tests --> DB
```
Settings reach the containers from `docker.env` (each person's copy of `docker.env.example`);
nothing private is in an image. Mailpit shares the web container's network, so the mail rule
"only localhost" holds in Docker unchanged. Django's own server, the public example database
password and the missing scheduler make this a development setup only
([handover](handover.md#not-done--your-decision)).

## Folder layout

```
config/
  settings/       base.py (shared, reads .env) · databases.py (the two PostgreSQL databases) · local.py
                  (the default) · test.py (pytest)
                  · production.py (a skeleton for a future server, not used yet)
  urls.py  wsgi.py  asgi.py
apps/             the Django apps, imported as apps.<app>; business rules in each app's
                  services/; each app has its own templates/<app>/ and static/<app>/
  directory/  timesheets/  projects/  compensation/  payroll/  audit/  analytics/  reports/
  notifications/
templates/        site-wide pages: base (sidebar layout), errors, login, style guide, shared includes
                  (icon, sidebar, stat tile, status badge, empty state, fields)
static/           css/tokens.css (design tokens) · css/theme.css (components) · js/ (theme, sidebar,
                  toasts, charts) · vendor/ (Bootstrap 5, HTMX, Chart.js, Inter, Lucide — no build step)
data/             employees_core.csv (the 13 core demo people)
tests/            conftest.py · factories.py · <app>/unit/ · <app>/integration/ · site/ · e2e/
scripts/          test_all.sh · audit.sh · check_browser.py · check_image.py · doctor.sh
                  · hooks/no_secrets.py · visual_review/ (screenshots)
                  · launchd/com.timesheet.reminders.plist (the Friday reminder schedule)
tasks.py          every make task without make or a shell (any system, and in Docker)
Dockerfile  compose.yaml  docker.env.example  docker/   the app, PostgreSQL and Mailpit in Docker
.github/workflows/ci.yml   what GitHub runs on every push
docs/             this documentation
Makefile          everyday commands (make help)
```

## Front end and design system

Pages are rendered on the server; the look comes from one design system
([D-176](decisions/D-176-change-14-design-system-sidebar-layout-and-dark-mode.md), started in [D-100](decisions/D-100-modern-ui-one-theme-stylesheet.md)).
The reference is the **style guide**, `/styleguide/` (admins only): every token, icon,
component and status badge in light and dark.

```mermaid
flowchart LR
    T["static/css/tokens.css<br/>--ts-* tokens, light + dark"] --> TH["static/css/theme.css<br/>Bootstrap mapping + components"]
    B["static/vendor/bootstrap"] --> TH
    V["static/vendor/inter (font)<br/>static/vendor/lucide (icon sprite)"] --> T
    TH --> BASE["templates/base.html<br/>sidebar · top bar · toasts"]
    NAV["directory/services/navigation.py<br/>groups and items (from menu_for)"] --> BASE
    INC["templates/includes/<br/>icon · stat_tile · status_badge · empty_state"] --> PAGES["page templates<br/>apps/*/templates"]
    BASE --> PAGES
    JS["static/js: theme-init.js · app.js · charts.js · keyboard.js<br/>+ every page script, loaded once"] --> BASE
```

| Piece | Where | What |
|---|---|---|
| Tokens | `static/css/tokens.css` | every colour (indigo brand, neutrals, meaning colours, the eight status tones, charts), type size, spacing, radius, shadow, focus ring — light on `:root`, dark on `[data-bs-theme="dark"]`. **No literal colour anywhere else.** |
| Theme | `static/css/theme.css` | maps the tokens onto Bootstrap's variables, then the components: layout, cards and stat tiles, tables, buttons, forms, badges, filter tabs, the filter bar, dialogs, toasts, empty states, the weekly grid |
| Font and icons | `static/vendor/inter/`, `static/vendor/lucide/sprite.svg` | Inter (SIL OFL 1.1) and Lucide (ISC), vendored with their licences; an icon is always `includes/icon.html` |
| Layout | `templates/base.html`, `templates/includes/sidebar.html` | sidebar (My work / Team / Reports / Payroll / Admin), top bar with the breadcrumb and the user menu, skip link, toasts; one page width for every page |
| Django Admin | `static/css/admin.css`, `templates/admin/base_site.html` | the admin's colour and font variables mapped to the tokens |
| Sidebar items | `apps/directory/services/navigation.py` | labels, icons and order; **what a person sees is `permissions.menu_for`**, and every page checks access itself |
| Theme and sidebar state | `static/js/theme-init.js`, `static/js/app.js` | follows the system; System / Light / Dark and the collapsed sidebar are remembered in the browser (`localStorage`), never on the server |
| Messages | Django messages → toasts in `base.html` | success and info leave after 6 s, warnings and errors stay; work without JavaScript |
| Status badges | `templates/includes/status_badge.html` | one component, one tone per status everywhere ([D-102](decisions/D-102-one-status-badge-component.md)) |
| Charts | `static/js/charts.js` | Chart.js colours from the tokens, re-coloured when the theme changes ([D-103](decisions/D-103-charts-use-the-tokens.md)); destroyed when their page leaves |
| Pages without a reload | `templates/base.html` (`hx-boost`, `hx-history-elt`), `static/js/app.js` | HTMX fetches links and forms; only `<main>` is swapped, and the sidebar's active item, breadcrumbs and toasts are copied from the answer ([D-179](decisions/D-179-change-15-pages-without-a-reload.md)) |
| Page scripts | `apps/*/static/*/*.js`, all loaded in `base.html` | each prepares its page inside `TS.onPage(...)`: first load, every swap, Back / Forward |
| Motion | `--ts-motion-*`, `--ts-ease` in `tokens.css`; "Motion" in `theme.css` | page fade, dialogs, menus, toasts, sidebar width; off with reduced motion ([D-180](decisions/D-180-change-15-motion-tokens-and-transitions.md)) |
| Copy last week, Fill across | `apps/timesheets/services/grid_rows.py` (`copy_last_week`, `fill_across`), `views/weeks.py` (`row_action`) | row actions on the week as typed; nothing saved ([D-183](decisions/D-183-change-15-copy-last-weeks-rows.md), [D-184](decisions/D-184-change-15-fill-across-the-weekdays.md)) |
| Command palette | `apps/directory/services/palette.py`, `/search/`, `static/js/palette.js`, `templates/includes/palette*.html` | ⌘K / Ctrl+K: pages, own weeks, projects, people — only what the person may open ([D-185](decisions/D-185-change-15-command-palette.md)) |
| Phone day view | `grid.js` (`dayView`), "one-day view" in `theme.css`, the day bar in `_grid.html` | one day at a time below 576 px; columns hidden, fields kept ([D-186](decisions/D-186-change-15-phone-day-view.md)) |
| Autosave note, keyboard | `apps/timesheets/static/timesheets/grid.js`, `static/js/keyboard.js`, `templates/includes/shortcuts.html` | the grid saves itself and shows "Saved at …" ([D-181](decisions/D-181-change-15-autosave-on-the-weekly-grid.md)); arrow keys in the grid and the `?` dialog ([D-182](decisions/D-182-change-15-keyboard-in-the-grid-and-shortcuts-help.md)) |

**Moving between pages** ([D-179](decisions/D-179-change-15-pages-without-a-reload.md)). The server always
answers with a whole page; what changes is what the browser does with it:

```mermaid
sequenceDiagram
    participant U as Person
    participant H as HTMX (body hx-boost)
    participant S as Django view
    participant A as static/js/app.js
    U->>H: clicks a link / sends a form
    H->>S: the same request as always (+ HX-Boosted header)
    S-->>H: the whole page
    H->>A: htmx:beforeSwap
    A-->>H: app page? swap only main#main · otherwise load it normally
    H->>A: htmx:afterSwap
    A->>A: copy active item, breadcrumbs, toasts · run TS.onPage starters
```

Downloads, Log out and the Admin are marked `hx-boost="false"` and load the ordinary way.
Back / Forward fetch the page again and replace the app shell; no page is kept in the browser.

Dark mode, keyboard use and contrast: every text/background pair of the tokens is WCAG 2.1 AA
in both themes (tested), one focus ring for every control, `prefers-reduced-motion` respected.
Every page starts at the same left edge beside the sidebar and has one maximum width
(`--ts-max-width`; only visitors' pages are centred), and a page's filters are one filter bar
(`.filter-bar`: one row, the Apply button next to the fields)
([D-178](decisions/D-178-change-14-part-b-one-page-width-filter-bar-admin-and-emails.md)). The Django Admin loads the tokens and
`static/css/admin.css`, which points the admin's own colour and font variables at the tokens
(it follows the app's theme; its pages are not restyled). `templates/500.html` and the email
templates cannot load a stylesheet, so they write the tokens' values inline — the only files
with literal colours, kept equal to the tokens by a test.

## Tech stack

Python 3.13 (managed by uv), Django 5.2 LTS, two PostgreSQL databases (psycopg 3; PostgreSQL 18
in Docker), django-environ, Argon2
(`argon2-cffi`) password hashing, django-axes (login lockout), Faker (demo data), openpyxl (Excel
downloads); Django templates + Bootstrap 5 + HTMX + Chart.js + the Inter font and Lucide icons
(all saved locally with their licences, no build step, no CDN);
pytest, pytest-django, factory_boy, time-machine, pytest-cov and Playwright for tests; Ruff for
lint. Email uses Django's own mail framework (no extra package); Mailpit, installed separately,
is the local test inbox.
