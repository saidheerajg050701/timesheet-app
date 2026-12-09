# Employee Timesheet App

[![CI](https://github.com/saidheerajg050701/timesheet-app/actions/workflows/ci.yml/badge.svg)](https://github.com/saidheerajg050701/timesheet-app/actions/workflows/ci.yml)

A web app that runs on your own computer for weekly timesheets, two-week approvals and a separate
payroll database. Employees enter their hours in a weekly grid (Sunday to Saturday, due Saturday
12:00), managers approve every two weeks, payroll finalizes one register per pay period, and HR
manages people, projects, pay and budgets. Built with Python 3.13, Django 5.2 and SQLite; no
cloud services.

## Quick start (about 10 minutes)

You need a Mac with macOS 13 or newer (Linux works too), **Git** (`git --version`; on a Mac
`xcode-select --install` if missing) and **uv** (`brew install uv`). Type each command in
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
Log in as **`dev2@yourcompany.com`** with your `DEMO_PASSWORD`. The menu is the sidebar on the
left (the ☰ button on a phone); your name at the top right opens Profile, the light/dark theme,
the keyboard shortcuts (or press **?**) and Log out; **⌘K** / **Ctrl+K** searches pages, your weeks, projects and (for managers, HR and payroll) people. Pages change without reloading, and your
own week saves itself as a draft while you work. Other demo logins:
`eng.manager@` (manager), `payroll@` (payroll), `hr@` (HR admin), all `@yourcompany.com` —
see [demo data](docs/runbooks/demo-data.md#logins). Stop the app with Control + C.

> Keep the folder out of iCloud *Desktop & Documents* syncing: it can damage the databases.
> `.env`, `db.sqlite3` and `payroll.sqlite3` are private and never committed.

## Documentation

| For | Read |
|---|---|
| **Using the app** | [Employee](docs/user-guides/employee.md) · [Manager](docs/user-guides/manager.md) · [Payroll](docs/user-guides/payroll.md) · [HR admin](docs/user-guides/hr-admin.md) |
| **Running it** | [Setup and updating](docs/runbooks/setup.md) · [Backup and restore](docs/runbooks/backup-restore.md) · [Payroll run](docs/runbooks/payroll-run.md) · [Demo data](docs/runbooks/demo-data.md) · [Email testing](docs/runbooks/email-testing.md) · [Updating packages](docs/runbooks/updating-packages.md) · [Troubleshooting](docs/runbooks/troubleshooting.md) |
| **Changing it** | [Contributing](CONTRIBUTING.md) · [Architecture](docs/architecture.md) · [Requirements](docs/requirements.md) · [Decisions (D-01 … D-187)](docs/decisions/README.md) · [Testing (T-01 … T-341)](docs/testing.md) |
| **History** | [Changelog](CHANGELOG.md) · [Build guide (how it was built, phase by phase)](docs/BUILD_GUIDE.md) |

Everyday commands (`make help` lists them; none deletes or reseeds data):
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

**It is off until you turn it on, and it never leaves this Mac.** The demo addresses are fake,
but `@yourcompany.com` may be a real domain on the internet, so:
- only addresses ending in `COMPANY_EMAIL_DOMAIN`, of active employees, are emailed;
- by default an email is only **printed in the Terminal** where the app runs;
- the only mail server allowed is one on this Mac (`localhost` / `127.0.0.1`), i.e. **Mailpit**.
  Any other server makes the app refuse to start (`notifications.E001`) and every send is
  checked again — unless `EMAIL_ALLOW_EXTERNAL=True`, which you should never set here;
- `seed_demo`, `import_employees`, `sync_payroll` and `build_registers` never send email.

**Test it with Mailpit** (a pretend mail server with an inbox at http://localhost:8025):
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

`scripts/launchd/com.timesheet.reminders.plist` runs the reminder every Friday at 09:00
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
Without the schedule: `make reminders-dry-run` lists who would get it, `make reminders` sends it.

## Known limitations (version 1)

Runs on one computer over plain HTTP — fine for one person or a trusted office network, not the
internet. Email only on this Mac (the Terminal or Mailpit) — no real mail delivery and no
password-reset email (HR resets passwords); no holiday calendar, no delegated approvals, one
company time zone. More in [requirements](docs/requirements.md#out-of-scope-for-version-1).

## License

All rights reserved — see [LICENSE](LICENSE).
