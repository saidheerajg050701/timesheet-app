# Setup: work on the app on your own computer

To change the app you run it on your own computer with uv, and PostgreSQL runs in Docker: the
tasks start it by themselves ([D-206](../decisions/D-206-change-17-postgresql-only.md)). About 10 minutes. Only want to use the app? The
README's [quick start](../../README.md#quick-start) runs everything in Docker. Problems:
[troubleshooting](troubleshooting.md).

## What you need

Everything in the README's [Before you start](../../README.md#before-you-start) (Git, Docker, a free
port 8000), and **uv** (macOS: `brew install uv`; Linux: `curl -LsSf https://astral.sh/uv/install.sh | sh`;
Windows: see [uv's install page](https://docs.astral.sh/uv/getting-started/installation/)). uv
downloads Python 3.13 by itself. Port **5433** must be free, too: the Docker database is published
there for this computer (`TIMESHEET_DB_PORT=5434` in `.env` and in your shell picks another).

## First run

Type each command in a terminal and check the ✅ result before going on.

1. **Download the app**
   ```bash
   git clone https://github.com/saidheerajg050701/timesheet-app.git ~/Documents/timesheet-app
   cd ~/Documents/timesheet-app
   ```
   ✅ `ls` shows `manage.py`.

   > **Keep it out of iCloud.** If your Mac syncs *Desktop & Documents Folders* to iCloud, turn
   > that off, or clone to `~/Projects/timesheet-app` instead.

2. **Check your computer** (macOS and Linux)
   ```bash
   bash scripts/doctor.sh
   ```
   ✅ `✅ Ready to RUN the app.` It checks Git, uv, Python 3.13, Docker and port 8000
   ([D-147](../decisions/D-147-doctor-sh-gives-two-answers.md)); *Ready to BUILD with Claude Code* matters only for working with Claude Code.

3. **Install the app's software**
   ```bash
   uv sync
   ```
   ✅ It ends with `Installed … packages`.

4. **Create the two private settings files**
   ```bash
   cp docker.env.example docker.env      # the Docker database (and the Docker app)
   cp .env.example .env                  # the app on your computer
   uv run python -c "import secrets; print(secrets.token_urlsafe(50))"
   ```
   In **both** files change `DJANGO_SECRET_KEY=` (the long random text just printed) and
   `DEMO_PASSWORD=` (12+ characters of your own); the example values are refused
   ([D-145](../decisions/D-145-the-secret-key-can-t-stay-the.md), [D-146](../decisions/D-146-seed-demo-refuses-the-example-demo-password.md)). Leave the database lines of `docker.env` as
   they are and those of `.env` commented out: the app then uses `docker.env`'s logins on
   127.0.0.1:5433. Both files are private and never committed.

5. **Start the app**
   ```bash
   make run                              # or: uv run python tasks.py run
   ```
   ✅ `Container timesheet-db-1 Healthy`, `Applying … OK` the first time, then
   `Starting development server at http://127.0.0.1:8000/`. It starts the Docker database,
   migrates both databases as their owners and runs the app with the app logins
   ([D-208](../decisions/D-208-change-17-owner-and-app-logins.md)). Stop the app with Control + C; the database keeps running
   (`docker compose stop db` stops it, the data stays).

6. **Fill in the demo company** (in a second terminal)
   ```bash
   make demo                             # or: uv run python tasks.py demo
   ```
   ✅ `Demo company created:` followed by counts. Open http://127.0.0.1:8000 and log in as
   `dev2@yourcompany.com` with your `DEMO_PASSWORD`. What it builds: [demo data](demo-data.md).

7. **Run the tests**
   ```bash
   make test                             # everything; make test-fast: no browser
   ```
   ✅ `All checks passed.` The tests make their own `test_` databases in the same Docker
   PostgreSQL; your demo data is not touched.

## First look

Log in as each of these (all use your `DEMO_PASSWORD`); the [user guides](../user-guides/)
explain every page.

| Log in as | What to look at |
|---|---|
| `dev2@yourcompany.com` (employee) | **Timesheets** → this week: the grid, **+ Add row**, click a day, the ⋮ row menu, **Save draft** / **Submit**. **Dashboard**. **Reports → Project hours** ([employee guide](../user-guides/employee.md)) |
| `eng.manager@yourcompany.com` (manager) | **Approvals**, **Change requests**, **Team**, **Reports → Project hours** and **Project budget** ([manager guide](../user-guides/manager.md)) |
| `payroll@yourcompany.com` (payroll) | **Payroll**: registers, **Pending approvals**, **Corrections**; **Reports → Project budget** ([payroll guide](../user-guides/payroll.md)) |
| `hr@yourcompany.com` (HR admin) | **Admin**: employees, pay, teams, projects, tasks, budgets ([HR guide](../user-guides/hr-admin.md)) |
| `ceo@yourcompany.com` (top manager) | **Team**: the whole company |

## Updating an existing copy

> An update can bring a database change (a *migration*). Back up first.

```bash
cd ~/Documents/timesheet-app
make backup                                          # both databases, backups/postgres/<date-time>/
git pull
uv sync
make migrate                                         # both databases, as their owners
```
Start the app again and reload the browser page once with ⌘⇧R. What changed in each version:
[CHANGELOG](../../CHANGELOG.md). Notes for older copies:

- **Change 17** (PostgreSQL only, [D-206](../decisions/D-206-change-17-postgresql-only.md) – [D-209](../decisions/D-209-change-17-backup-and-restore-of-both-databases.md)): the app no longer uses `db.sqlite3`
  and `payroll.sqlite3` ([what to do with them](backup-restore.md#the-old-sqlite-files)). Copy the
  database lines of `docker.env.example` into your `docker.env` (four logins), start the Docker
  database over with `docker compose down --volumes`, then `make run` and `make demo`. A
  database that still holds pay in the main database refuses migration `directory 0006`: that is
  the moment to start over (demo data only).
- `migrate` adds the 9 standard tasks (PLN, DES, DEV, TST, REL, SUP, SEC, DOC, MTG) and allows
  them on every existing project (Change 10), and renames older PRJ-xxx project codes to I-xxx
  (Change 10b).
- **Only once**, if you exported payroll with a version from before the pay period registers
  (Change 8): `uv run python manage.py build_registers` (safe to repeat; see
  [payroll run](payroll-run.md#registers-for-older-exports)).

## Letting others on your network use it

For a small, trusted office network only (plain HTTP, [D-97](../decisions/D-097-manage-py-check-deploy-https-only-warnings.md)): add your computer's IP address to
`DJANGO_ALLOWED_HOSTS` in `.env`, run `make run` and then, instead, `uv run python manage.py
runserver 0.0.0.0:8000`, and share `http://<your-ip>:8000`. For company-wide use, move to a server
with HTTPS ([backup and restore → On a company server](backup-restore.md#on-a-company-server);
`config/settings/production.py` is a skeleton for that, not used yet).

## To change the app (developers)

`bash scripts/doctor.sh` should also say `✅ Ready to BUILD with Claude Code`. That needs:

| Tool | Check | Install |
|---|---|---|
| Xcode Command Line Tools (Mac) | `xcode-select -p` | `xcode-select --install` |
| Homebrew (Mac) | `brew --version` | see https://brew.sh |
| Claude Code | `claude --version` | `curl -fsSL https://claude.ai/install.sh \| bash`, then a new Terminal |
| Antigravity (editor; needed only for *Ready to BUILD*) | `ls -d /Applications/Antigravity.app` | antigravity.google/download |
| Git name and email | `git config --show-origin user.name` | `git config --global user.name "Your Name"` and `user.email` |
| Chromium for the browser tests | — | `uv run playwright install chromium` (once, and again after a Playwright update; `make test` tells you) |

- Do **not** set an `ANTHROPIC_API_KEY` environment variable: Claude Code would bill that key
  instead of your Claude plan.
- Your home folder must not be a Git repository: `cd ~ && git rev-parse --show-toplevel` should
  say `fatal: not a git repository`.

Then read [CONTRIBUTING](../../CONTRIBUTING.md), [architecture](../architecture.md) and
[testing](../testing.md).
