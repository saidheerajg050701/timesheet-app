# Handover

For the developers and testers who take this project over. It tells you what the app is, how to
start and test it in ten minutes, where its rules live, what the tests cover — and what has
**not** been done, because those decisions are yours.

The app is complete as a locally run application (version 1 plus later changes, see the
[changelog](../CHANGELOG.md)). It has never been deployed to a server and has never held real
employee data beyond the owner's own trial use.

## What the app does

Weekly timesheets for a company, the approvals around them, and the hand-off to payroll.

| Who | Does what | Guide |
|---|---|---|
| **Employee** | Enters hours in a weekly grid (Sunday–Saturday) by project and task, or leave; submits by Saturday 12:00; asks for a change after that | [Employee](user-guides/employee.md) |
| **Manager** | Approves or rejects each person's two-week pay period, can edit or unlock a week, sees the team's numbers | [Manager](user-guides/manager.md) |
| **Payroll** | Sees a register per pay period, finalizes and exports it once everyone is approved, marks it paid; later corrections become adjustments | [Payroll](user-guides/payroll.md) |
| **HR admin** | Manages people, teams, projects, tasks, pay and budgets; imports employees; reads the audit log and the email log | [HR admin](user-guides/hr-admin.md) |

Everything else follows from four ideas:

1. **Two databases.** Everyday data in one; approved hours are *copied* into a separate
   payroll database, where records are never edited, only superseded.
2. **Every action by a manager, HR or payroll is audited**, and what an email says is built
   from that audit row.
3. **Rules live in plain, tested functions** (`apps/<app>/services/`), never in views or
   templates.
4. **Nothing leaves the computer** unless someone decides otherwise: no cloud service, no CDN,
   email only to a local test inbox.

The full list of what it must do is [requirements](requirements.md); how it is built is
[architecture](architecture.md); why each rule is the way it is, is one file per decision in
[decisions](decisions/README.md) (D-01 … D-205).

## Start it

With **Git and Docker** on Windows, macOS or Linux (README, [quick start A](../README.md#a-docker-on-any-system-about-10-minutes)):

```bash
git clone https://github.com/saidheerajg050701/timesheet-app.git
cd timesheet-app
cp docker.env.example docker.env        # then change DJANGO_SECRET_KEY and DEMO_PASSWORD in it
docker compose up -d --build            # the app, PostgreSQL, Mailpit
docker compose exec web python tasks.py demo
```
The app is at http://127.0.0.1:8000 (log in as `dev2@yourcompany.com`, `eng.manager@`,
`payroll@` or `hr@yourcompany.com` with your `DEMO_PASSWORD`); the emails it sends are at
http://127.0.0.1:8025. Details: [Docker runbook](runbooks/docker.md). Without Docker, on macOS
or Linux with SQLite: [quick start B](../README.md#b-macos-or-linux-without-docker-about-10-minutes)
and the [setup runbook](runbooks/setup.md).

## Test it

```bash
docker compose run --rm tests           # everything, on PostgreSQL, browser tests included
```
or, without Docker, `make test` (= `bash scripts/test_all.sh` = `uv run python tasks.py test`),
on SQLite. Either runs, in order: Ruff, "no forgotten migration", Django's system check, the
unit and integration tests with coverage, and the browser tests (Playwright, Chromium).

- **505 automated tests**, about 98 % line coverage of `apps/` and `config/`; every test passes
  on **SQLite and PostgreSQL** ([D-188](decisions/D-188-refactor-r4b-postgresql-support.md)).
- **GitHub Actions** runs the same script on both databases on every push and pull request,
  plus the pre-commit checks, a secrets scan of the history, a vulnerability check of the
  packages and a build of the Docker images — with no stored secret
  ([D-187](decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md)).
- [Testing guide](testing.md): how the tests are laid out, how to write one, and the
  catalogue of every rule's test (T-01 … T-419).

**What the tests cover:** every business rule in the services (entry rules, deadlines and
locking, approvals, payroll publish / supersede / adjustments / registers, pay and costs,
reports, permissions for every role and page, the audit log, emails and their safety rules,
imports and demo data); every page through Django's test client; and the main journeys in a
real browser on desktop and phone sizes (grid, autosave, approvals, payroll, reports, admin,
navigation, keyboard, expired login).

**What they do not cover:** load or performance under many simultaneous users, security
testing beyond the framework's protections and the permission tests, accessibility beyond
colour contrast and keyboard checks, browsers other than Chromium, real email delivery, and
anything about a production deployment.

## Where the rules live

| If you want to change … | Look in |
|---|---|
| who may see or do what | `apps/directory/services/permissions.py` (every view calls it; the menu is `navigation.py`) |
| what a valid time entry is | `apps/timesheets/services/validation.py`, with `apps/projects/services/tasks.py` |
| weeks, deadlines, pay periods | `apps/timesheets/services/calendar.py` (never weekday arithmetic elsewhere) |
| saving, submitting, autosave | `apps/timesheets/services/weeks.py` (`save_week`) |
| approvals, rejections, unlocking, manager edits | `apps/timesheets/services/approvals.py`, `changes.py` |
| what payroll receives | `apps/payroll/services/publish.py` (idempotent), `adjustments.py`, `register/` |
| pay rates and labour cost | `apps/compensation/services/pay.py`, `apps/reports/services/project_costs.py` |
| the reports | `apps/reports/services/project_report/` |
| emails | `apps/notifications/` only (`services/events.py`, `send.py`, `safety.py`) |
| the audit log | `apps/audit/services/log.py` (`record`) |
| settings | `config/settings/` (`base.py`, `databases.py`; values from the environment) |
| the look | `static/css/tokens.css`, `theme.css`, `templates/includes/`, the style guide at `/styleguide/` |

Conventions that keep it consistent are in [CONTRIBUTING](../CONTRIBUTING.md) and, for work
with Claude Code, [CLAUDE.md](../CLAUDE.md): durations are whole minutes, money is `Decimal`
cents, statuses are `TextChoices`, payroll records are append-only, the same behaviour on both
databases, every new rule gets a decision file and a test in the same change.

## Every command, on any system

`make <task>` (macOS, Linux) = `uv run python tasks.py <task>` (any system with uv) =
`docker compose exec web python tasks.py <task>` (any system with Docker). `python tasks.py`
alone lists them. No task deletes or reseeds data. The tasks that need the test tools (`test`,
`test-fast`, `e2e`, `lint`) run in the tests container:
`docker compose run --rm tests python tasks.py <task>`.

## NOT DONE — your decision

None of this exists yet. Each item is a decision for the team, not an oversight to patch
quietly; the notes say what is there today and what to watch for.

1. **Production web server and settings.** The app runs on Django's development server, also
   in Docker. For production choose a WSGI/ASGI server (e.g. gunicorn or uvicorn) behind a
   reverse proxy with HTTPS. `config/settings/production.py` is an unused skeleton (HTTPS-only
   cookies, HSTS, logging to stdout): review it against `manage.py check --deploy`. Static
   files are served by a Django view today (`config/urls.py`, D-131); decide between that,
   WhiteNoise, or the proxy/CDN with `collectstatic`. Set `DJANGO_ALLOWED_HOSTS` and a real
   `DJANGO_SECRET_KEY` from a secret store; behind a proxy on another host name add Django's
   `CSRF_TRUSTED_ORIGINS` to the production settings (nothing reads it today). **Set
   `TRUSTED_PROXY_COUNT`** to the number of proxies in front of the app: with 0 everyone behind
   the proxy seems to have one address, and wrong passwords would lock them all out (D-201).
2. **Scheduler and background work.** There is no scheduler and no queue. The Friday reminder
   is one command (`send_timesheet_reminders --scheduled`, safe to call repeatedly); emails are
   sent inside the web request after the database commit. Decide on cron, a cloud scheduler or
   a queue (Celery, RQ …), and whether email should move off the request.
3. **Company login / single sign-on.** People sign up with an invitation from HR and log in with
   a password (Argon2, lockout, reset by email, logins that end by themselves; D-197 – D-201).
   There is no SSO, no SAML/OIDC and no MFA.
4. **Real email.** Mail is refused unless it goes to a local test inbox
   (`EMAIL_LOCAL_ONLY`, `notifications.E001`, D-175); only addresses of the company domain are
   ever emailed. The production skeleton already switches the local-only rule off
   (`EMAIL_LOCAL_ONLY = False`): check that this is what you want before you use it. Choose a
   mail provider, set up SPF/DKIM, and decide what to do with bounces.
5. **Backups.** `backup_db` copies the two SQLite files and nothing else. On PostgreSQL
   nothing is backed up: set up `pg_dump` or the hosting provider's backups for **both**
   databases, taken together (payroll records point at main-database data by code and date),
   and rehearse a restore.
6. **Monitoring and logs.** No error tracking, no metrics, no uptime check, no log shipping.
   A server error is written to the console with its traceback and no data (D-195); pay amounts are never logged (D-167) — keep it that way.
7. **Cloud hosting.** Nothing is chosen: where it runs, how it is built and released, how
   secrets are stored, who has access. The Dockerfile's `app` image is a reasonable starting
   point (non-root, locked packages), not a production image. Create PostgreSQL databases in
   "C" sort order (D-188; `migrate` warns otherwise).
   Give **each database its own user** (D-205); the production settings refuse one user for both.
   For example, as the server's administrator:
   ```sql
   CREATE ROLE timesheet LOGIN PASSWORD '…';
   CREATE ROLE timesheet_payroll LOGIN PASSWORD '…';          -- another password
   CREATE DATABASE timesheet         OWNER timesheet         TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C';
   CREATE DATABASE timesheet_payroll OWNER timesheet_payroll TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C';
   REVOKE CONNECT ON DATABASE timesheet, timesheet_payroll FROM PUBLIC;
   ```
   **What this protects, and what not:** the payroll login keeps the registers and approved hours
   apart. **Salaries and hourly rates are in the main database**, next to the employees, and so
   are the audit rows of pay changes: whoever has the main login can read them. The app itself
   needs both logins.
8. **Moving real data.** No tool moves data from the SQLite files to PostgreSQL, on purpose:
   it needs a rehearsed plan (both databases at one moment, sequences reset with
   `sqlsequencereset`, counts and payroll totals compared before and after). Until then
   PostgreSQL holds demo data only.

Smaller known gaps are listed in [requirements → out of scope](requirements.md#out-of-scope-for-version-1)
(no holiday calendar, no delegated approvals, one company time zone) and in the README's
"Known limitations".

## Tell the team on day one

Before the first command, everyone goes through this checklist for Docker (the same as
[Before you start](../README.md#before-you-start) in the README; measured in December 2026):

- [ ] **System:** Windows 10/11 with WSL 2 (`wsl --version` ✅ 2.1.5 or higher), macOS 13 or newer, or
  Linux. Docker Desktop itself needs Windows 10 22H2 / 11 23H2, or one of the three newest macOS
  versions (now 15 or newer). Nobody has tried Windows yet. On an older Mac use [quick start B](../README.md#b-macos-or-linux-without-docker-about-10-minutes).
- [ ] **Git** ([download](https://git-scm.com/downloads)): `git --version` ✅ `git version 2.47` or higher.
- [ ] **Docker with Compose v2 or newer** ([Docker Desktop](https://docs.docker.com/get-started/get-docker/) for Windows and macOS, [Docker Engine](https://docs.docker.com/engine/install/) for Linux): `docker --version` ✅ `27.5` or higher,
  `docker compose version` ✅ `v2.33` or higher (tested from these up to Git 2.56, Docker 29.10, Compose `v5.8`).
- [ ] **Docker Desktop is open and running** before any command: `docker info` ✅ shows `Total Memory`
  (the three checks above answer even when Docker is not running).
- [ ] **Rights and licence:** installing Docker or WSL 2 may need administrator rights. Docker Desktop needs
  a paid licence in companies with more than 250 employees or $10 million yearly revenue. Free
  alternatives, not tested with this app: Rancher Desktop, Podman Desktop, Colima (macOS).
- [ ] **Internet** for the first start: about 220 MB, 1–2 minutes at 100 Mbit/s. The first test run loads
  another 520 MB and takes about 9 minutes. Docker Desktop's own installer is about 600 MB.
- [ ] **Memory and disk:** a computer with 8 GB, 4 GB of it for Docker so the browser tests run reliably
  (Mac: Settings → Resources; Windows gives half by itself). Least tested: 2 GB. Disk: 10 GB free
  besides Docker Desktop; the app takes 1.7 GB, with the tests 4.9 GB, and rebuilds add more.
- [ ] **Ports 8000 and 8025 are free:** ✅ http://127.0.0.1:8000 and http://127.0.0.1:8025 show nothing yet.
  Others: `TIMESHEET_PORT=8001 TIMESHEET_MAILPIT_PORT=8026 docker compose up -d` (PowerShell: first
  `$env:TIMESHEET_PORT=8001; $env:TIMESHEET_MAILPIT_PORT=8026`), and the same port in `SITE_URL` in `docker.env`.
- [ ] **A plain-text editor** for `docker.env`: Notepad, TextEdit or VS Code, not Word.

Then:

1. Start with this page and README quick start A; the demo logins are in the README under
   "After you log in".
2. Run the tests with `docker compose run --rm tests` (lint or one kind of test:
   `docker compose run --rm tests python tasks.py <task>`). A browser test that fails only now
   and then is a finding: report it.
3. `docker.env` needs two lines changed, or the web container stops; the first line of
   `docker compose logs web` says so.
4. Demo data only. No real names, emails or pay until "Before real data" below is done.
5. Managers see their team's hourly rates on Reports → Project budget on purpose
   ([D-170](decisions/D-170-reports-project-budget-who-sees-what.md)).
6. Windows has been tried by nobody yet: say what happens.
7. A server error shows its traceback in the console (`docker compose logs web`), never the
   data that was sent ([D-195](decisions/D-195-refactor-r4c-server-errors-are-logged-without-data.md)).

## Before real data

The final readiness review (December 2026) said **no** to real employee and pay data until the
company has done these. Each is a decision or a piece of work for the team, on top of "NOT
DONE" above.

1. Decide all eight "NOT DONE" items (server and HTTPS, scheduler, login, real email, backups,
   monitoring, hosting, moving data).
2. ✅ **Done in the code (Change 16, D-198):** sign-up only through an invitation HR emails to the
   employee's company address. Still yours: real email (NOT DONE, 4), or SSO instead.
3. Decide who may see hourly rates. Managers (their tree) and payroll (everyone) see them on
   Project budget, and a salaried person's rate × 2,080 is the salary; the page also shows
   each rate used, so a raise can be read off.
4. Check each copy of the data for a register saved for a date that is not a pay period
   (the read-only command in [payroll run](runbooks/payroll-run.md#a-register-for-a-date-that-is-not-a-pay-period)); the app refuses such dates since
   Refactor R4c.
5. Keep the tests for CSRF, the security headers and "no saved copies" (T-363 … T-367) green
   through the move to a real web server and proxy.
6. ✅ **Partly done (Change 16):** logins end after 30 idle minutes and 12 hours (D-200), and the
   lockout counts by network address without letting anyone lock a colleague out (D-201). Still
   open: **MFA or SSO**, and setting `TRUSTED_PROXY_COUNT` behind your proxy.
7. Encrypt the databases and the backups (pay is stored in plain form, in the **main** database,
   and every backup holds it), and rehearse a restore. ✅ **Done in the code (Change 16, D-205):**
   the payroll database has its own login in Docker and in GitHub's tests, and production
   settings insist on it (NOT DONE, 7 shows the commands). Still open: salaries stay behind the
   main login; moving them behind the payroll login would be a change of its own.
8. Add monitoring and an error tracker; keep amounts and form data out of every log.
9. Write retention and privacy rules (nothing can be deleted today). ✅ **Done in the code
   (Change 16, D-202):** who looked at pay, costs or payroll hours is recorded (Admin → Pay
   views). Still yours: how long to keep that record, who reads it, and telling people about it.
10. Have payroll, HR and legal confirm the pay rules: overtime above the expected weekly
    hours, no holiday calendar, the app's own CSV format.
11. Move the repository to a company account, decide public or private, and turn on branch
    protection, secret scanning and Dependabot.
12. Run a load test and an independent security test.
13. ✅ **Done in the code (Change 16, D-204):** `seed_demo` refuses to build the demo company when
    either database holds any data, and always with production settings. Never turn
    `DEMO_ALLOWED` on there.

**Loading the company's own data** is prepared: [real data import](runbooks/real-data-import.md) says which files,
which columns, in which order, and how to check the result (D-203).

## Keeping it healthy

- **Before every commit:** `make hooks` once, then the pre-commit checks run by themselves
  (no `.env`, database, backup or secret can be committed).
- **Packages:** [updating packages](runbooks/updating-packages.md) (Django 5.2 LTS, Python 3.13;
  `make audit`).
- **A change:** [CONTRIBUTING](../CONTRIBUTING.md) — decision, tests, docs, `make test` on both
  databases, changelog.
- **When something breaks:** [troubleshooting](runbooks/troubleshooting.md).
