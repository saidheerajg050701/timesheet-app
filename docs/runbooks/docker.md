# Docker

The app, PostgreSQL and a test inbox for email in three containers, for **local development
and testing** on Windows, macOS or Linux ([D-189](../decisions/D-189-refactor-r4b-docker-for-local-development.md)).
You need only Git and Docker. This is not a production setup: see the
[handover](../handover.md#not-done--your-decision).

## What runs

| Container | What it is | Reach it at |
|---|---|---|
| `web` | the app (Django's own server); migrates both databases each time it starts | http://127.0.0.1:8000 |
| `db` | PostgreSQL 18 with two databases, `timesheet` and `timesheet_payroll`, in "C" sort order; data in the volume `timesheet_pgdata` | only from the other containers |
| `mailpit` | a test inbox: every email the app sends lands here and goes nowhere else | http://127.0.0.1:8025 |
| `tests` | the app with its test tools and Chromium; runs only when you ask | — |

Only your own computer can reach the two addresses. Settings come from `docker.env`.

## First start

```bash
cp docker.env.example docker.env      # Windows (Command Prompt): copy docker.env.example docker.env
docker run --rm python:3.13-slim python -c "import secrets; print(secrets.token_urlsafe(50))"
```
In `docker.env` change two lines: `DJANGO_SECRET_KEY=` → the text just printed, and
`DEMO_PASSWORD=` → your own password (12+ characters). Then:
```bash
docker compose up -d --build                    # ✅ web, db and mailpit are "Started" / "Healthy"
docker compose exec web python tasks.py demo    # ✅ "Demo company created:"
```
Log in at http://127.0.0.1:8000 as `dev2@yourcompany.com` (employee), `eng.manager@` (manager),
`payroll@` or `hr@yourcompany.com` with your `DEMO_PASSWORD`.

## Everyday

| To | Run |
|---|---|
| start / stop (data stays) | `docker compose up -d` / `docker compose down` |
| see the app's output | `docker compose logs -f web` |
| the full test suite | `docker compose run --rm tests` |
| the fast tests only | `docker compose run --rm tests python tasks.py test-fast` |
| a task that needs no test tools (`check`, `migrate`, `demo`, `reminders-dry-run` …) | `docker compose exec web python tasks.py` lists them |
| `lint`, `test-fast`, `e2e` | `docker compose run --rm tests python tasks.py <task>` (in `web` they answer with this command: the app image holds no test tools, [D-196](../decisions/D-196-refactor-r4c-first-day-in-docker.md)) |
| a Django command | `docker compose exec web python manage.py <command>` |
| after changing code | `docker compose up -d --build` — or keep `docker compose up --watch` running: saved files are copied in and the app reloads |
| after `git pull` | `docker compose up -d --build` (the web container migrates on start) |
| **start over** with empty databases | `docker compose down --volumes`, then *First start*'s last two commands |
| remove everything Docker made here | `docker compose down --volumes --rmi local` |

**Two database logins** ([D-205](../decisions/D-205-change-16-a-login-for-each-database.md)). The main and the payroll database each have their own user, and
neither can open the other's. Is your `docker.env` from before Change 16? It keeps working with one
login, and the app shows the warning `directory.W003`. To get the two logins: replace the lines
from `POSTGRES_USER` to `PAYROLL_DATABASE_URL` in `docker.env` with those of `docker.env.example`,
then *start over* (this empties the databases: demo data only).

**The tests** run on PostgreSQL inside Docker. pytest creates and removes its own
`test_timesheet` and `test_timesheet_payroll` databases; your demo data is not touched. The
first run builds the test image (it downloads Chromium), which takes a few minutes.

**Email.** Notifications are on in Docker, and the only place mail can go is the `mailpit`
container: it shares the web container's network, so the app sends to `localhost:1025` and the
app's rule "only a mail server on localhost" ([D-175](../decisions/D-175-change-13-email-notifications-local-only.md))
holds unchanged. Mailpit keeps messages in memory until it stops and forwards nothing. Try it:
`docker compose exec web python tasks.py reminders-dry-run`, then `… reminders`, and open
http://127.0.0.1:8025.

**The Friday reminder** is not scheduled in Docker (the team chooses a scheduler). The command
for any scheduler: `docker compose exec -T web python manage.py send_timesheet_reminders --scheduled`.

## What is private

- `docker.env` is yours: never committed (Git ignores it and the pre-commit guard refuses it)
  and never copied into an image (`.dockerignore`).
- The database password in `docker.env.example` is **public and for local development only**.
  The database has no published port, so only the containers can reach it. Never reuse this
  file, the password or `compose.yaml` on a server.
- The images contain no `.env`, no database file and no backup: `docker run --rm timesheet-app:local python scripts/check_image.py`.
- The app runs as an ordinary user (`app`), not as root.

## If something goes wrong

| What you see | What to do |
|---|---|
| `env file … docker.env not found` | `cp docker.env.example docker.env` and change its two lines |
| http://127.0.0.1:8000 doesn't answer, `docker compose ps` shows no healthy `web`, and the first line of `docker compose logs web` says `docker.env still has the example value of DJANGO_SECRET_KEY` | put a real random value in `docker.env`, then `docker compose up -d` |
| `seed_demo` says "Set DEMO_PASSWORD" or refuses the example | choose your own `DEMO_PASSWORD` in `docker.env`, then `docker compose up -d` and run `demo` again |
| `demo` refuses because there is data already | the demo company is built once. To rebuild it: *start over* above |
| `port is already allocated` / `address already in use` | something else uses 8000 or 8025 (your own `make run`, a Mailpit of your own). Stop it, or choose other ports: `TIMESHEET_PORT=8001 TIMESHEET_MAILPIT_PORT=8026 docker compose up -d` |
| http://localhost:8025 shows an empty inbox, but mail was sent | a Mailpit of your own is running on this computer and answers on `localhost`. Use http://127.0.0.1:8025, or another port as above |
| You changed `docker.env` and nothing happened | `docker compose up -d` recreates the containers with the new values |
| You changed the database user or password in `docker.env` after the first start | the volume still has the old ones: *start over* above |
| Windows: `exec … no such file or directory` for a script | the checkout has Windows line endings from before `.gitattributes`: `git add --renormalize .` or clone again |
| a `directory.W002` warning about sort order | the database was not created in "C" order (not possible with this compose file; on your own PostgreSQL see [architecture](../architecture.md#two-databases-and-the-router)) |
