# D-189: Refactor R4b – Docker for local development: the app, PostgreSQL and Mailpit

- **Status:** Accepted
- **Area:** Tooling
- **From:** Refactor R4b – PostgreSQL, Docker and "runs on any OS", Part B (`58557d8`)
- **Recorded:** 2026-12-09

## Context

The project is handed to a team whose members use Windows, macOS and Linux. They should need
only Git and Docker to run, seed and test the app, on PostgreSQL ([D-188](D-188-refactor-r4b-postgresql-support.md)).
The owner's rules: nothing secret in an image, in a compose file or in a log; Docker settings
in a separate example file that each person copies; local database passwords clearly marked as
such; emails in Docker only to Mailpit; no production decisions taken on the team's behalf.

## Decision

**Images** (`Dockerfile`): `python:3.13-slim`, packages installed with uv exactly as locked
(`uv sync --locked`), an ordinary user (`app`, uid 1000), base images pinned to an exact digest.
Two targets: `app` (the app only, no development packages) and `test` (plus pytest, Ruff,
Playwright and Chromium). `.dockerignore` keeps `.env*`, `docker.env`, `*.sqlite3`, `backups/`
and `.git/` out of every build; `scripts/check_image.py` checks an image for them.

**Containers** (`compose.yaml`, project name `timesheet`):
- `web`: the `app` image; on start it migrates both databases, then runs Django's own server on
  port 8000. A production web server is not chosen here.
- `db`: PostgreSQL 18 with a health check and the named volume `timesheet_pgdata`; created in
  "C" sort order; `docker/postgres/10-create-databases.sql` makes the two databases
  (with a login for each since [D-205](D-205-change-16-a-login-for-each-database.md)).
  No port is published.
- `mailpit`: the only place mail can go. It runs with `network_mode: "service:web"`, so the app
  sends to `localhost:1025` and the local-only mail rule of [D-175](D-175-change-13-email-notifications-local-only.md)
  stays exactly as it is — no host name was added to it. Mailpit forwards nothing.
- `tests` (profile `tools`, started only by `docker compose run --rm tests`): the `test` image
  running `python tasks.py test` on PostgreSQL.
- Published ports are bound to `127.0.0.1` (8000 the app, 8025 Mailpit's inbox; `TIMESHEET_PORT`
  and `TIMESHEET_MAILPIT_PORT` choose others).

**Settings** come from `docker.env`, copied by each person from `docker.env.example`.
(The name `.env.docker.example` would be refused by the pre-commit guard, and `docker.env` is
refused by it, by `.gitignore` and by `.dockerignore`.) The example's database password is the
public value `local-development-only`, marked as local development only and registered in the
secrets guard's known fake values; its `DJANGO_SECRET_KEY` and `DEMO_PASSWORD` are the
placeholders the app refuses ([D-145](D-145-the-secret-key-can-t-stay-the.md), [D-146](D-146-seed-demo-refuses-the-example-demo-password.md)),
so nobody can start with them unchanged. Notifications are on in Docker.

**One command each:** start `docker compose up -d --build`; demo company
`docker compose exec web python tasks.py demo`; tests `docker compose run --rm tests`; stop
`docker compose down`; reset `docker compose down --volumes`.

**GitHub Actions** builds both images, checks the compose file with the example settings and
checks the app image for private files and a non-root user. Nothing is pushed or uploaded.

**Not decided here** (docs/handover.md, "NOT DONE"): production web server and settings, a
scheduler, real email, backups, monitoring, hosting, moving real data.

## Consequences

- **Checked by:** [T-353](../testing.md#t-353), [T-339](../testing.md#t-339)
- **Cited in code:** [`Dockerfile`](../../Dockerfile), [`compose.yaml`](../../compose.yaml), [`docker.env.example`](../../docker.env.example), [`.dockerignore`](../../.dockerignore), [`docker/postgres/10-create-databases.sql`](../../docker/postgres/10-create-databases.sql), [`scripts/check_image.py`](../../scripts/check_image.py), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)
- **Related decisions:** [D-175](D-175-change-13-email-notifications-local-only.md), [D-187](D-187-refactor-r4a-package-updates-pre-commit-and-ci.md), [D-188](D-188-refactor-r4b-postgresql-support.md), [D-190](D-190-refactor-r4b-any-os-task-runner.md)
