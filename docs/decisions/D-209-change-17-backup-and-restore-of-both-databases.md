# D-209: Change 17 – backup and restore of both databases together

- **Status:** Accepted
- **Area:** Operations
- **From:** Change 17 – PostgreSQL only, secured as in a company (`561facf`)
- **Recorded:** 2026-12-14

## Context

`backup_db` copied the two SQLite files ([D-72](D-072-backup-db-copies-both-databases-with-sqlite.md)); on PostgreSQL there was no backup and no
restore. The two databases belong together: payroll records and pay point at people and
approvals in the main database.

## Decision

- **`make backup`** (`tasks.py backup` → `manage.py backup_databases`, as the owners) writes
  `backups/postgres/<date-time>/` with `main.dump` and `payroll.dump` (pg_dump, custom format)
  and `backup.json` with each file's size and SHA-256. The folder and files are readable by this
  computer's user only. While both are dumped the payroll writer lock is held, so no pay change,
  payroll record or register is written in between; payroll is dumped first.
- **`make restore BACKUP=<folder>`** (`tasks.py restore <folder>` → `restore_databases`) takes a
  whole backup folder, never one file, and refuses unless both files are there, named in
  `backup.json` and unchanged. It asks the person to type `restore`, stops the Docker web
  container, refuses while the app is connected, **takes a safety backup first**, then replaces
  each database **in one transaction** as its owner (everything it owns dropped, the dump read
  in). If the second database fails, both are put back from the safety backup. Then it migrates
  (rights and any newer tables) and starts the web container again.
- PostgreSQL's tools must be of the server's version or newer: installed ones when they are,
  otherwise those inside the Docker `db` container. The test image and GitHub install
  PostgreSQL 18's client tools.
- A test **rehearses a full restore** of both test databases.

## Consequences

- Backups hold salaries, rates and everything else: encrypt them, keep them off this computer,
  and limit who can read them. Where they go on a server, how often and how long they are kept
  remain the team's (handover, NOT DONE 5).
- **Changes:** [D-072](D-072-backup-db-copies-both-databases-with-sqlite.md) (backup_db is gone).
- **Checked by:** [T-427](../testing.md#t-427), [T-428](../testing.md#t-428), [T-429](../testing.md#t-429)
- **Cited in code:** [`apps/directory/services/backups.py`](../../apps/directory/services/backups.py), [`apps/directory/management/commands/backup_databases.py`](../../apps/directory/management/commands/backup_databases.py), [`apps/directory/management/commands/restore_databases.py`](../../apps/directory/management/commands/restore_databases.py), [`tasks.py`](../../tasks.py)
- **Related decisions:** [D-206](D-206-change-17-postgresql-only.md), [D-207](D-207-change-17-pay-in-the-payroll-database.md), [D-208](D-208-change-17-owner-and-app-logins.md)

## Changed after Change 20

[D-222](D-222-backup-and-restore-on-a-docker-only-copy.md): on a copy used with Docker only (only `docker.env`), backup and restore run in a one-off container of the app image, which has PostgreSQL's tools now.
