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
[decisions](decisions/README.md) (D-01 … D-190).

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

- **439 automated tests**, about 98 % line coverage of `apps/` and `config/`; every test passes
  on **SQLite and PostgreSQL** ([D-188](decisions/D-188-refactor-r4b-postgresql-support.md)).
- **GitHub Actions** runs the same script on both databases on every push and pull request,
  plus the pre-commit checks, a secrets scan of the history, a vulnerability check of the
  packages and a build of the Docker images — with no stored secret
  ([D-187](decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md)).
- [Testing guide](testing.md): how the tests are laid out, how to write one, and the
  catalogue of every rule's test (T-01 … T-356).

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
alone lists them. No task deletes or reseeds data.

## NOT DONE — your decision

None of this exists yet. Each item is a decision for the team, not an oversight to patch
quietly; the notes say what is there today and what to watch for.

1. **Production web server and settings.** The app runs on Django's development server, also
   in Docker. For production choose a WSGI/ASGI server (e.g. gunicorn or uvicorn) behind a
   reverse proxy with HTTPS. `config/settings/production.py` is an unused skeleton (HTTPS-only
   cookies, HSTS, logging to stdout): review it against `manage.py check --deploy`. Static
   files are served by a Django view today (`config/urls.py`, D-131); decide between that,
   WhiteNoise, or the proxy/CDN with `collectstatic`. Set `ALLOWED_HOSTS`,
   `CSRF_TRUSTED_ORIGINS` and a real `DJANGO_SECRET_KEY` from a secret store.
2. **Scheduler and background work.** There is no scheduler and no queue. The Friday reminder
   is one command (`send_timesheet_reminders --scheduled`, safe to call repeatedly); emails are
   sent inside the web request after the database commit. Decide on cron, a cloud scheduler or
   a queue (Celery, RQ …), and whether email should move off the request.
3. **Company login / single sign-on.** People sign up with a company email and a password
   (Argon2, lockout after failed tries, HR resets). There is no SSO, no SAML/OIDC, no MFA and
   no password-reset email.
4. **Real email.** Mail is refused unless it goes to a local test inbox
   (`EMAIL_LOCAL_ONLY`, `notifications.E001`, D-175); only addresses of the company domain are
   ever emailed. Choose a mail provider, turn the local-only rule off in production settings
   deliberately, set up SPF/DKIM, and decide what to do with bounces.
5. **Backups.** `backup_db` copies the two SQLite files and nothing else. On PostgreSQL
   nothing is backed up: set up `pg_dump` or the hosting provider's backups for **both**
   databases, taken together (payroll records point at main-database data by code and date),
   and rehearse a restore.
6. **Monitoring and logs.** No error tracking, no metrics, no uptime check, no log shipping.
   The app logs to the console; pay amounts are never logged (D-167) — keep it that way.
7. **Cloud hosting.** Nothing is chosen: where it runs, how it is built and released, how
   secrets are stored, who has access. The Dockerfile's `app` image is a reasonable starting
   point (non-root, locked packages), not a production image. Create PostgreSQL databases in
   "C" sort order (D-188; `migrate` warns otherwise).
8. **Moving real data.** No tool moves data from the SQLite files to PostgreSQL, on purpose:
   it needs a rehearsed plan (both databases at one moment, sequences reset with
   `sqlsequencereset`, counts and payroll totals compared before and after). Until then
   PostgreSQL holds demo data only.

Smaller known gaps are listed in [requirements → out of scope](requirements.md#out-of-scope-for-version-1)
(no holiday calendar, no delegated approvals, one company time zone) and in the README's
"Known limitations".

## Keeping it healthy

- **Before every commit:** `make hooks` once, then the pre-commit checks run by themselves
  (no `.env`, database, backup or secret can be committed).
- **Packages:** [updating packages](runbooks/updating-packages.md) (Django 5.2 LTS, Python 3.13;
  `make audit`).
- **A change:** [CONTRIBUTING](../CONTRIBUTING.md) — decision, tests, docs, `make test` on both
  databases, changelog.
- **When something breaks:** [troubleshooting](runbooks/troubleshooting.md).
