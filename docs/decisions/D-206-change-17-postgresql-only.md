# D-206: Change 17 – PostgreSQL only

- **Status:** Accepted
- **Area:** Architecture
- **From:** Change 17 – PostgreSQL only, secured as in a company (commit pending)
- **Recorded:** 2026-12-14

## Context

The app ran on two SQLite files by default and on two PostgreSQL databases when both addresses
were set ([D-188](D-188-refactor-r4b-postgresql-support.md)). Every rule was tested twice, and a company server would use
PostgreSQL anyway. The team leader decided: one database type.

## Decision

**The app uses two PostgreSQL databases, always.** There is no SQLite branch in the settings, the
checks, the tasks, the tests or the GitHub workflow, and `backup_db` (SQLite copies) is gone
([D-209](D-209-change-17-backup-and-restore-of-both-databases.md) replaces it).

- **Your own computer:** with no database address set, the app uses the two databases of
  `docker.env.example` in the Docker `db` container, published on **127.0.0.1:5433** (5432 is
  often taken by a PostgreSQL of one's own; `TIMESHEET_DB_PORT` changes it). `make run`,
  `make test`, `make test-fast`, `make e2e`, `make migrate`, `make demo`, `make backup` and
  `make restore` — and their `tasks.py` twins — start that container first (`tasks.py
  database`). `make run` also migrates, as the web container does.
- **Docker, GitHub and a server** set the addresses, and nothing is started.
- Production settings refuse the local default.
- The rules that PostgreSQL needs stated outright stay: "C" sort order (W002), leave rows first,
  one writer for payroll, values that fit their columns, no NUL characters (D-188).
- `.gitignore`, `.dockerignore`, the pre-commit guard and `.claude/settings.json` still refuse
  `*.sqlite3` files, so the old files can never be committed, copied into an image or deleted
  by Claude Code.

## Consequences

- The README has one quick start (Docker); working on the code uses `make run` / `make test`
  with PostgreSQL in Docker. Quick start B (SQLite without Docker) is gone.
- The owner's old SQLite files are not used any more and were not touched; what to do with them is
  in [backup and restore](../runbooks/backup-restore.md#the-old-sqlite-files).
- The tests run once (not once per database); T-113 and T-351 (SQLite backups) are retired.
- **Changes:** [D-188](D-188-refactor-r4b-postgresql-support.md) (both databases → PostgreSQL only), [D-072](D-072-backup-db-copies-both-databases-with-sqlite.md) (backup_db).
- **Checked by:** [T-344](../testing.md#t-344), [T-339](../testing.md#t-339), [T-353](../testing.md#t-353), [T-354](../testing.md#t-354), [T-429](../testing.md#t-429)
- **Cited in code:** [`config/settings/databases.py`](../../config/settings/databases.py), [`tasks.py`](../../tasks.py), [`compose.yaml`](../../compose.yaml), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml)
- **Related decisions:** [D-188](D-188-refactor-r4b-postgresql-support.md), [D-189](D-189-refactor-r4b-docker-for-local-development.md), [D-190](D-190-refactor-r4b-any-os-task-runner.md), [D-208](D-208-change-17-owner-and-app-logins.md), [D-209](D-209-change-17-backup-and-restore-of-both-databases.md)
