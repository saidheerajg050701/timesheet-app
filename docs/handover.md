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

1. **Two PostgreSQL databases.** Everyday data in one; approved hours are *copied* into a
   separate payroll database, where records are never edited, only superseded — and all pay
   lives there, too. Each database has an owner login (tables) and an app login (rows only).
2. **Every action by a manager, HR or payroll is audited**, and what an email says is built
   from that audit row.
3. **Rules live in plain, tested functions** (`apps/<app>/services/`), never in views or
   templates.
4. **Nothing leaves the computer** unless someone decides otherwise: no cloud service, no CDN,
   email only to a local test inbox.

The full list of what it must do is [requirements](requirements.md); how it is built is
[architecture](architecture.md); why each rule is the way it is, is one file per decision in
[decisions](decisions/README.md) (D-01 … D-234).

## Start it

With **Git and Docker** on Windows, macOS or Linux (README, [quick start](../README.md#quick-start)):

```bash
git clone https://github.com/saidheerajg050701/timesheet-app.git
cd timesheet-app
cp docker.env.example docker.env        # then change DJANGO_SECRET_KEY and DEMO_PASSWORD in it
docker compose up -d --build            # the app, PostgreSQL, Mailpit
docker compose exec web python tasks.py demo
```
The app is at http://127.0.0.1:8000 (log in as `dev2@yourcompany.com`, `eng.manager@`,
`payroll@` or `hr@yourcompany.com` with your `DEMO_PASSWORD`); the emails it sends are at
http://127.0.0.1:8025. Details: [Docker runbook](runbooks/docker.md). To work on the code with
uv on your own computer — `make run` and `make test` start PostgreSQL in Docker by themselves —
see the [setup runbook](runbooks/setup.md).

## Test it

```bash
docker compose run --rm tests           # everything, on PostgreSQL, browser tests included
```
or, with uv on your own computer, `make test` (= `bash scripts/test_all.sh` = `uv run python
tasks.py test`), which starts the Docker database first. Either runs, in order: Ruff, "no
forgotten migration", Django's system check, the unit and integration tests with coverage, and
the browser tests (Playwright, Chromium).

- **574 automated tests**, about 99 % line coverage of `apps/` and `config/`, on PostgreSQL
  ([D-206](decisions/D-206-change-17-postgresql-only.md)). The unit and integration tests run with the app login's rights
  ([D-208](decisions/D-208-change-17-owner-and-app-logins.md)); one rehearses a full backup and restore.
- **GitHub Actions** runs the same script on every push and pull request,
  plus the pre-commit checks, a secrets scan of the history, a vulnerability check of the
  packages and a build of the Docker images — with no stored secret
  ([D-187](decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md)).
- [Testing guide](testing.md): how the tests are laid out, how to write one, and the
  catalogue of every rule's test (T-01 … T-490).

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
| project codes, adding a missing project, review and merge | `apps/projects/services/codes.py` (every typed code; format = `PROJECT_CODE_PATTERN`), `added_projects.py`, `review.py`, `merge.py` |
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
3. **Company login / single sign-on.** The team leader decided: no SSO. Employees create their
   own login with a link sent to their company email (or an HR invitation) and log in with a
   password (Argon2, lockout, reset by email, logins that end by themselves; D-197 – D-201,
   D-215, D-216). There is no SAML/OIDC and no MFA: decide whether two-step sign-in is needed.
4. **Real email.** Mail is refused unless it goes to a local test inbox
   (`EMAIL_LOCAL_ONLY`, `notifications.E001`, D-175); only addresses of the company domain are
   ever emailed. The production skeleton already switches the local-only rule off
   (`EMAIL_LOCAL_ONLY = False`): check that this is what you want before you use it. Choose a
   mail provider, set up SPF/DKIM, and decide what to do with bounces.
5. **Backups.** `make backup` / `make restore` back up and restore **both** databases together
   with `pg_dump`, for the Docker databases on one computer (D-209; [backup and restore](runbooks/backup-restore.md)).
   Nothing is scheduled and nothing leaves the computer: decide where server backups go
   (encrypted — they hold every salary), how often, how long they are kept, who may restore,
   and rehearse a restore on the server.
6. **Monitoring and logs.** No error tracking, no metrics, no uptime check, no log shipping.
   A server error is written to the console with its traceback and no data (D-195); pay amounts are never logged (D-167) — keep it that way.
7. **Cloud hosting.** Nothing is chosen: where it runs, how it is built and released, how
   secrets are stored, who has access. The Dockerfile's `app` image is a reasonable starting
   point (non-root, locked packages), not a production image. Create PostgreSQL databases in
   "C" sort order (D-188; `migrate` warns otherwise).
   Give **each database an owner and an app login** (D-205, D-208); the production settings
   refuse fewer than four different users. The SQL for a server is in
   [backup and restore → On a company server](runbooks/backup-restore.md#on-a-company-server). Give the web process only
   the two app logins; the owner logins belong where migrations and backups run.
   **What this protects, and what not:** **Salaries and hourly rates are in the payroll
   database**, with the approved hours and registers, and the audit rows of pay changes hold no
   amounts (D-207): whoever has only the main login reads no pay. The app logins can't change
   tables or rewrite the audit log, pay views or pay history. The app itself needs both app
   logins, so this does not protect against someone who controls the app's server.
8. **Moving real data.** Real data is loaded from files ([real data import](runbooks/real-data-import.md), D-203) into
   empty databases. No tool moves data from the old SQLite files (the app no longer uses them,
   D-206), on purpose. Until "Before real data" is done the databases hold demo data only.

Smaller known gaps are listed in [requirements → out of scope](requirements.md#out-of-scope-for-version-1)
(no holiday calendar, no delegated approvals, one company time zone) and in the README's
"Known limitations".

## Tell the team on day one

Before the first command, everyone goes through this checklist for Docker (the same as
[Before you start](../README.md#before-you-start) in the README; measured in December 2026):

- [ ] **System:** Windows 10/11 with WSL 2 (`wsl --version` ✅ 2.1.5 or higher), macOS 13 or newer, or
  Linux. Docker Desktop itself needs Windows 10 22H2 / 11 23H2, or one of the three newest macOS
  versions (now 15 or newer). Nobody has tried Windows yet.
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

1. Start with this page and the README's quick start; the demo logins are in the README under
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
2. ✅ **Done in the code (Change 16 and 19, D-198, D-215):** a login is made only with a one-time
   link sent to the employee's company address — asked for on "Create your login", or an HR
   invitation; HR admins hear of every new login with a role (D-216). Still yours: **real email**
   (NOT DONE, 4): without it nobody can create a login.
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
7. Encrypt the databases and the backups (pay is stored in plain form, in the **payroll**
   database, and every backup holds it), and rehearse a restore on the server. ✅ **Done in the
   code (Change 16 and 17, D-205, D-207 – D-209):** all pay is behind the payroll logins; each
   database has an owner and a rows-only app login, which can't change the audit log, pay views
   or pay history; `make backup` / `make restore` handle both databases together, and a test
   rehearses a restore.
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
which columns, in which order, and how to check the result (D-203). The **employees file can be
the company's own export, unedited**: HR matches its columns once, the app remembers them (D-210).
No file ever sets the HR admin or payroll role: those are given in the app (D-211); the first HR
admin is made by `createsuperuser`. Leavers come from an end date or status column; people
missing from the file are only listed (D-212). Hours entered after someone's last working day are
kept but count nowhere, and payroll is corrected the usual way (D-213). Projects carry the
**company's own codes**, taken from the projects file as given (D-217, D-221).

**Ask the company for its project code format** and set `PROJECT_CODE_PATTERN` and
`PROJECT_CODE_FORMAT` (`.env` / `docker.env`; at the start: I, then letters, digits or dashes, at
most 20 characters). Employees can add a project that is missing while entering a timesheet; HR
reviews them in Admin → Projects → Projects to review (D-218, D-219). Decide whether to limit how
many one person adds per day (`PROJECT_ADDS_PER_DAY`, off at the start).

**Tasks work the same way** (Change 21): ask the company for its **task** code format too
(`TASK_CODE_PATTERN` / `TASK_CODE_FORMAT`; at the start 2 to 10 letters or digits). Employees can
add a missing task on their project, or use an existing task there; HR reviews them in Admin →
Projects → Tasks → Tasks to review, can make one available on all projects, and merges duplicates
(D-223 – D-226). New projects start with the **standard** tasks (the nine you have). The daily
limit is `TASK_ADDS_PER_DAY` (off at the start).

**Day-to-day maintenance is uploads, not a developer** (Change 22): HR keeps people, teams,
projects, tasks and pay current on **Admin → Data uploads** — Download current data, change it in
Excel, upload it back; every file is checked first, big changes need "I have checked this", and
everything is in the Upload history (D-228 – D-233). Give HR the guide that is on that page,
[maintaining the data](runbooks/maintaining-data.md) (D-234). Decide with the company how long an
uploaded file is kept (`UPLOAD_FILES_KEEP_DAYS`, 30 at the start; files hold names and, for pay,
amounts) and from what share a change warns (`UPLOAD_WARNING_PERCENT`, 10). Old files are removed
whenever someone opens Data uploads; a scheduler, if the company adds one, can run
`manage.py remove_old_upload_files` too.

## Keeping it healthy

- **Before every commit:** `make hooks` once, then the pre-commit checks run by themselves
  (no `.env`, database, backup or secret can be committed).
- **Packages:** [updating packages](runbooks/updating-packages.md) (Django 5.2 LTS, Python 3.13;
  `make audit`).
- **A change:** [CONTRIBUTING](../CONTRIBUTING.md) — decision, tests, docs, `make test` on both
  databases, changelog.
- **When something breaks:** [troubleshooting](runbooks/troubleshooting.md).
