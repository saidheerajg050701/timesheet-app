# D-222: Backup and restore on a copy used with Docker only

- **Status:** Accepted
- **Area:** Operations
- **From:** Fix after Change 20 – backup and restore with only docker.env (commit `acdf395`)
- **Recorded:** 2026-12-14

## Context

Rehearsing a hand-over on a fresh copy of the project (from `git archive`: no `.env`, only
`docker.env`, as the README's quick start sets it up), `python tasks.py restore …` stopped with
"Set the DJANGO_SECRET_KEY environment variable" before changing anything. Backup and restore ran
Django **on the computer**, which reads its settings from `.env`; a Docker-only user has them
only in `docker.env`, which only the containers read. The `web` image had no PostgreSQL tools.

## Decision

- **A copy used with Docker only** — no `.env` in the project folder and no `DATABASE_URL` in the
  environment (`tasks.settings_only_in_docker`) — runs `tasks.py backup` and `restore` in a
  **one-off container of the app image**: `docker compose run --rm -T … web python manage.py
  backup_databases` / `restore_databases`, as the databases' owners (`TIMESHEET_DB_LOGIN=owner`).
  The container reads `docker.env` itself (compose `env_file`), so **no setting is read or shown
  on the computer**; the rules stay in `apps/directory/services/backups.py`, one copy.
- The project's `backups/` folder is shared with the container (made first, so it belongs to the
  user; on macOS and Linux the container writes as the user, `--user uid:gid`; Windows needs no
  such option). `--dir FOLDER` is shared as `/backup-to`; a backup folder outside `backups/` is
  shared read-only as `/restore-from`. A folder that isn't there is refused before anything starts.
  The web container is stopped and started around a restore, as before.
- **PostgreSQL 18's tools** (pg_dump, pg_restore, psql) move from the test image to the base both
  images share, so the app image has them.
- **With a `.env`** (the owner's own set-up), a database address set (GitHub, a server, inside a
  container) nothing changes: the backup and restore run there with those settings.
- Standard library only, never a shell: the same on macOS, Linux and Windows (D-190).

## Consequences

- **Checked by:** [T-465](../testing.md#t-465), [T-466](../testing.md#t-466), [T-429](../testing.md#t-429), [T-427](../testing.md#t-427)
- **Cited in code:** [`tasks.py`](../../tasks.py), [`Dockerfile`](../../Dockerfile), [`apps/directory/services/backups.py`](../../apps/directory/services/backups.py)
- **Related decisions:** [D-209](D-209-change-17-backup-and-restore-of-both-databases.md), [D-190](D-190-refactor-r4b-any-os-task-runner.md), [D-196](D-196-refactor-r4c-first-day-in-docker.md), [D-208](D-208-change-17-owner-and-app-logins.md)
