# Employee Timesheet App

[![CI](https://github.com/saidheerajg050701/timesheet-app/actions/workflows/ci.yml/badge.svg)](https://github.com/saidheerajg050701/timesheet-app/actions/workflows/ci.yml)

A web app for weekly timesheets, two-week approvals and a separate payroll database. Employees
enter their hours in a weekly grid (Sunday to Saturday, due Saturday 12:00), managers approve
every two weeks, payroll finalizes one register per pay period, and HR manages people,
projects, pay and budgets. Built with Python 3.13 and Django 5.2; it runs on SQLite (two files,
nothing to install) or PostgreSQL, on Windows, macOS and Linux, with or without Docker. No
cloud services. **New to the project? Start with the [handover](docs/handover.md).**

## Before you start

For Docker (quick starts A and C); measured in December 2026.

- [ ] **System:** Windows 10/11 with WSL 2 (`wsl --version` ✅ 2.1.5 or higher), macOS 13 or newer, or
  Linux. Docker Desktop itself needs Windows 10 22H2 / 11 23H2, or one of the three newest macOS
  versions (now 15 or newer). Nobody has tried Windows yet. On an older Mac use [quick start B](#b-macos-or-linux-without-docker-about-10-minutes).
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

## Quick start

Three ways in. All three end at the same app and the same demo logins.

| | You need | Database | Best for |
|---|---|---|---|
| [A. Docker](#a-docker-on-any-system-about-10-minutes) | Git and Docker | PostgreSQL | a team; Windows, macOS, Linux |
| [B. Without Docker](#b-macos-or-linux-without-docker-about-10-minutes) | Git and uv | SQLite (two files) | one person on a Mac or Linux |
| [C. Windows notes](#c-windows-notes) | Git and Docker Desktop | PostgreSQL | Windows |

### A. Docker, on any system (about 10 minutes)

First go through [Before you start](#before-you-start). You need **Git** and **Docker** (Docker
Desktop on Windows and macOS; Docker Engine with the Compose plugin on Linux). Nothing else: Python, PostgreSQL and the test browser are inside the
containers. More detail and troubleshooting: [Docker](docs/runbooks/docker.md).

```bash
git clone https://github.com/saidheerajg050701/timesheet-app.git
cd timesheet-app
cp docker.env.example docker.env      # Windows (Command Prompt): copy docker.env.example docker.env
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(50))"
```
Open `docker.env` in any text editor and **change two lines** (the example values are refused):
`DJANGO_SECRET_KEY=` → the long random text just printed; `DEMO_PASSWORD=` → a password of your
own, 12+ characters. Then:
```bash
docker compose up -d --build                    # ✅ three containers: web, db, mailpit
docker compose ps                               # ✅ web says "healthy" after a few seconds
docker compose exec web python tasks.py demo    # ✅ "Demo company created:" (once)
```
If `web` is not there or not healthy, `docker compose logs web` says why in its first line —
almost always that `docker.env` still has an example value: change the two lines, then
`docker compose up -d` again.
- The app: **http://127.0.0.1:8000** — log in as `dev2@yourcompany.com` with your `DEMO_PASSWORD`
  (what you see then, and the other demo logins: [After you log in](#after-you-log-in)).
- Every email the app sends: **http://127.0.0.1:8025** (Mailpit, a test inbox; nothing leaves
  your computer).

| To | Run |
|---|---|
| run the full test suite (browser tests included) | `docker compose run --rm tests` |
| see what the app is doing | `docker compose logs -f web` |
| stop (the data stays) | `docker compose down` |
| start again | `docker compose up -d` |
| start over with empty databases | `docker compose down --volumes`, then the two commands above |
| an everyday task (`check`, `migrate`, `demo`, `reminders-dry-run` …) | `docker compose exec web python tasks.py` lists them |
| lint or one kind of test (`lint`, `test-fast`, `e2e`) | `docker compose run --rm tests python tasks.py <task>` — the test tools are only in the `tests` container |

`docker.env` is private and never committed. Its database password is a public example for the
PostgreSQL container on your own computer only — **never use this setup on a server**.

### B. macOS or Linux, without Docker (about 10 minutes)

You need macOS 13 or newer or Linux, **Git** (`git --version`; on a Mac
`xcode-select --install` if missing) and **uv** (macOS: `brew install uv`; Linux: see [uv's install page](https://docs.astral.sh/uv/getting-started/installation/)). Type each command in
Terminal and check the ✅ result. More detail: [setup](docs/runbooks/setup.md).

```bash
git clone https://github.com/saidheerajg050701/timesheet-app.git ~/Documents/timesheet-app
cd ~/Documents/timesheet-app
bash scripts/doctor.sh                # ✅ "Ready to RUN the app."
uv sync                               # ✅ "Installed … packages" (downloads Python 3.13 if needed)
cp .env.example .env
uv run python -c "import secrets; print(secrets.token_urlsafe(50))"
open -e .env                          # any text editor on Linux
```
In `.env`, **change two lines** (the example values are refused): `DJANGO_SECRET_KEY=` → the
long random text just printed; `DEMO_PASSWORD=` → a password of your own, 12+ characters. Then:
```bash
uv run python manage.py check                         # ✅ "System check identified no issues"
uv run python manage.py migrate
uv run python manage.py migrate --database=payroll    # ✅ db.sqlite3 and payroll.sqlite3 exist
uv run python manage.py seed_demo                     # ✅ "Demo company created:"
uv run python manage.py runserver                     # ✅ open http://127.0.0.1:8000
```
Log in as **`dev2@yourcompany.com`** with your `DEMO_PASSWORD` — what you see then, and the other
demo logins: [After you log in](#after-you-log-in). Stop the app with Control + C.

> Keep the folder out of iCloud *Desktop & Documents* syncing: it can damage the databases.
> `.env`, `db.sqlite3` and `payroll.sqlite3` are private and never committed.

### C. Windows notes

- **Use quick start A,** after [Before you start](#before-you-start). With Docker Desktop (WSL 2 backend, the default) everything runs in
  Linux containers; Git and Docker are all you install. The commands in A work in PowerShell,
  Command Prompt and Git Bash (only `cp` differs: `copy` in Command Prompt).
- **Line endings:** the repository's `.gitattributes` makes Git check every text file out with
  Unix line endings, so scripts work inside the containers whatever your Git settings are.
- **No `make`, no bash needed.** Every `make` task has a twin in [`tasks.py`](tasks.py):
  `docker compose exec web python tasks.py` lists them (`check`, `migrate`, `demo`,
  `reminders-dry-run` …); the tasks that need the test tools (`test`, `test-fast`, `e2e`,
  `lint`) run in the tests container: `docker compose run --rm tests python tasks.py <task>`. `scripts/doctor.sh`, the `Makefile` and the launchd
  file are conveniences for macOS and Linux only.
- **Running it without Docker on Windows** (uv and Python directly) is not tested; the team can
  decide whether to support it. `uv run python tasks.py <task>` is the entry point if you try.

## After you log in

The menu is the sidebar on the left (the ☰ button on a phone). Your name at the top right opens
Profile, the light/dark theme, the keyboard shortcuts (or press **?**) and Log out.
**⌘K** / **Ctrl+K** searches pages, your weeks, projects and (for managers, HR and payroll)
people. Pages change without reloading, and your own week saves itself as a draft while you
work.

The demo company has a login for every role. All use the `DEMO_PASSWORD` you chose yourself in
`.env` or `docker.env`:

| Log in as | Role | What they see |
|---|---|---|
| `dev2@yourcompany.com` | Employee | their own timesheets, dashboard and hours report |
| `eng.manager@yourcompany.com` | Manager | plus Approvals, Change requests and their team |
| `eng.director@yourcompany.com` | Director (a manager of managers) | the same for everyone below them |
| `hr@yourcompany.com` | HR admin | everyone, and the Admin: people, projects, pay, budgets |
| `payroll@yourcompany.com` | Payroll | the pay period registers and Project budget |

Every demo login, and addresses for trying sign-up: [demo data](docs/runbooks/demo-data.md#logins).

## Documentation

| For | Read |
|---|---|
| **Using the app** | [Employee](docs/user-guides/employee.md) · [Manager](docs/user-guides/manager.md) · [Payroll](docs/user-guides/payroll.md) · [HR admin](docs/user-guides/hr-admin.md) |
| **Running it** | [Handover](docs/handover.md) · [Setup and updating](docs/runbooks/setup.md) · [Docker](docs/runbooks/docker.md) · [Backup and restore](docs/runbooks/backup-restore.md) · [Payroll run](docs/runbooks/payroll-run.md) · [Demo data](docs/runbooks/demo-data.md) · [Email testing](docs/runbooks/email-testing.md) · [Real data import](docs/runbooks/real-data-import.md) · [Updating packages](docs/runbooks/updating-packages.md) · [Troubleshooting](docs/runbooks/troubleshooting.md) |
| **Changing it** | [Contributing](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Requirements](docs/requirements.md) · [Decisions (D-01 … D-205)](docs/decisions/README.md) · [Testing (T-01 … T-419)](docs/testing.md) |
| **History** | [Changelog](CHANGELOG.md) · [Build guide (how it was built, phase by phase)](docs/BUILD_GUIDE.md) |

Everyday commands (`make help` lists them; none deletes or reseeds data). Each has a twin that
needs no `make` and no Unix shell — `uv run python tasks.py <task>`, or in Docker
`docker compose exec web python tasks.py <task>` (lint and the tests:
`docker compose run --rm tests python tasks.py <task>`; [D-190](docs/decisions/D-190-refactor-r4b-any-os-task-runner.md), [D-196](docs/decisions/D-196-refactor-r4c-first-day-in-docker.md)):
```bash
make run          # start the app (http://127.0.0.1:8000)
make test         # everything: lint, checks, tests with coverage, browser tests
                  # (says so first if the test browser is missing: uv run playwright install chromium)
make test-fast    # unit + integration tests
make backup       # back up both databases
make migrate      # migrate both databases
make reminders-dry-run   # who would get this week's timesheet reminder (sends nothing)
make hooks        # once: turn on the checks that run before every commit
make audit        # check the package versions for known vulnerabilities
```

**Safety rails** ([D-187](docs/decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md)): after `make hooks`, every commit is checked first —
a commit that contains `.env`, a database, a backup or something that looks like a password
or key is refused. On GitHub the same checks and the whole test suite run on every push; the
badge at the top of this page is green when the latest run passed.

## Email notifications

The app can email a **Friday reminder** to people who haven't submitted their week, a
**confirmation** when someone submits, a notice to their **manager** (submitted, or edited and
resubmitted after an unlock or a rejection), and the **approved / rejected / unlocked / change
request / edited by your manager** emails. Each is sent once, only after the action is saved;
a mail problem never stops the action. Pay and costs never appear in an email. Full list and
a step-by-step test: [Email testing](docs/runbooks/email-testing.md).

**It is off until you turn it on, and it never leaves this computer.** (In Docker it is on, and
every email goes to the Mailpit container: http://127.0.0.1:8025.) The demo addresses are fake,
but `@yourcompany.com` may be a real domain on the internet, so:
- only addresses ending in `COMPANY_EMAIL_DOMAIN`, of active employees, are emailed;
- by default an email is only **printed in the Terminal** where the app runs;
- the only mail server allowed is one on this Mac (`localhost` / `127.0.0.1`), i.e. **Mailpit**.
  Any other server makes the app refuse to start (`notifications.E001`) and every send is
  checked again — unless `EMAIL_ALLOW_EXTERNAL=True`, which you should never set here;
- `seed_demo`, `import_employees`, `sync_payroll` and `build_registers` never send email.

**Test it with Mailpit without Docker** (a pretend mail server with an inbox at
http://127.0.0.1:8025; macOS shown, other systems: [mailpit.axllent.org](https://mailpit.axllent.org/docs/install/)):
```bash
brew install mailpit
mailpit                                   # keep this window open
```
In `.env` set these four lines, then restart the app (`make run`):
```
NOTIFICATIONS_ENABLED=True
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=localhost
EMAIL_PORT=1025
```
HR sees every email in **Admin → Email logs** (read-only), with **Send reminders now** and
**Preview emails**.

### The Friday schedule

The app has no scheduler of its own. The reminder is **one command that any scheduler can
call**, every Friday at `REMINDER_TIME` (09:00 company time) or a little later:

```bash
uv run python manage.py send_timesheet_reminders --scheduled
```
- With `--scheduled` it only sends between Friday `REMINDER_TIME` and the Saturday 12:00 PM
  deadline; called at any other time it sends nothing and says "Not sent". Each person gets it
  at most once per week, however often it is called. It exits with 0 when nothing went wrong.
- In Docker: `docker compose exec -T web python manage.py send_timesheet_reminders --scheduled`.
- **cron** (Linux, macOS): `0 9 * * 5 cd /path/to/timesheet-app && uv run python manage.py send_timesheet_reminders --scheduled`
  (cron uses the computer's time zone; set it to the company's, or call the command hourly on
  Fridays — the command itself decides whether it is time).
- **Windows Task Scheduler:** a weekly task, Fridays 09:00, action `docker` with the arguments
  `compose exec -T web python manage.py send_timesheet_reminders --scheduled`, "Start in" the
  project folder.
- **A cloud scheduler or a job queue** calls the same command in the app's environment. Which
  scheduler the team uses is its decision ([handover](docs/handover.md#not-done--your-decision)).
- By hand: `make reminders-dry-run` lists who would get it, `make reminders` sends it now.

**Optional example for one Mac (launchd).** `scripts/launchd/com.timesheet.reminders.plist` runs the reminder every Friday at 09:00
(`REMINDER_TIME`) while you are logged in on this Mac; if the Mac was asleep, it runs on
waking, but only until the Saturday 12:00 PM deadline. Nothing is installed until you run:
```bash
# install
mkdir -p ~/Library/LaunchAgents ~/Library/Logs
cp scripts/launchd/com.timesheet.reminders.plist ~/Library/LaunchAgents/
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.timesheet.reminders.plist
# check that it is loaded
launchctl print gui/$(id -u)/com.timesheet.reminders | head -20
# run it once now (outside Friday 09:00 – Saturday 12:00 it only logs "Not sent")
launchctl kickstart gui/$(id -u)/com.timesheet.reminders
tail ~/Library/Logs/timesheet-reminders.log
# remove it
launchctl bootout gui/$(id -u)/com.timesheet.reminders
rm ~/Library/LaunchAgents/com.timesheet.reminders.plist
```

## Known limitations (version 1)

Runs on one computer over plain HTTP — fine for one person or a trusted office network, not the
internet. Email only on this computer (the Terminal or Mailpit) — no real mail delivery and no
password-reset email (HR resets passwords); no holiday calendar, no delegated approvals, one
company time zone. More in [requirements](docs/requirements.md#out-of-scope-for-version-1), and what a
team still has to decide before production in the [handover](docs/handover.md#not-done--your-decision).

## License

All rights reserved — see [LICENSE](LICENSE).
