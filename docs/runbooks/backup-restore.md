# Backup and restore

The app keeps its data in two PostgreSQL databases: `timesheet` (people, timesheets, approvals,
projects, the audit log) and `timesheet_payroll` (pay, approved hours, registers). They belong
together: **they are always backed up and restored together**, never one without the other
([D-209](../decisions/D-209-change-17-backup-and-restore-of-both-databases.md)).

> **A backup holds every salary, rate and pay record**, and everything else. Keep backups
> encrypted, off this computer, and readable only by the people who may restore. The folder and
> its files are made readable by your own user only; Git, Docker images and the commit check
> never take them.

## Back up

```bash
python tasks.py backup               # or: make backup   (or: uv run python tasks.py backup)
```
Run it from the project folder, on this computer (macOS, Linux or Windows; any Python 3 — the
tasks need nothing else).

- **Which settings:** with a `.env` here (or `DATABASE_URL` set), the backup runs here with those
  settings, as always. With **only `docker.env`** — a copy used with Docker only, as the README's
  quick start sets it up — it runs in a **one-off container of the app image** (`docker compose
  run --rm web python manage.py backup_databases`), which reads `docker.env` itself: no setting
  is read or shown on this computer, and PostgreSQL's tools come with the image
  ([D-222](../decisions/D-222-backup-and-restore-on-a-docker-only-copy.md)). The backups folder of this project is shared with the container,
  so the backup lands here; on macOS and Linux the container writes as you.
- Starts the Docker database first if needed, then, as the databases' **owners**, writes one new
  folder `backups/postgres/<date-time>/` (e.g. `2026-12-14_103000`) with
  - `payroll.dump` and `main.dump` — PostgreSQL's own `pg_dump` files;
  - `backup.json` — when, and each file's size and checksum.
- While both are written, nothing is written to payroll or pay (the payroll writer lock), so
  the two match. The app keeps running.
- Another folder: `python tasks.py backup --dir /Volumes/backup-disk/timesheet` (with only
  `docker.env`, that folder is shared with the container too).
- PostgreSQL's tools must be version 18 or newer: installed ones are used when they are (both
  Docker images have them), else those inside the Docker `db` container (a Mac usually has older
  ones).
- Updated the code? `docker compose up -d --build` first, so the one-off container has it too.

Your old SQLite copies in `backups/` are not touched (see [the old SQLite files](#the-old-sqlite-files)).

## Restore

```bash
python tasks.py restore backups/postgres/2026-12-14_103000
# or: make restore BACKUP=backups/postgres/2026-12-14_103000
```
With only `docker.env` it runs in a one-off app container, like the backup; a backup folder
outside `backups/` (a USB disk …) is shared with it read-only. A folder that isn't there is
refused before anything starts.
1. It checks the folder: **both** files must be there, named in `backup.json` and unchanged
   (same size and checksum). Otherwise it refuses and changes nothing.
2. It tells you what it will replace and asks you to type `restore`.
3. It stops the Docker web container (the app must not be connected), takes a **safety backup**
   of what is there now (`backups/postgres/<date-time>-before-restore/`), then replaces the
   payroll and then the main database, **each in one transaction**. If the second fails, both are
   put back from the safety backup.
4. It migrates (the app logins' rights, and any table newer than the backup) and starts the web
   container again.

Everything written after the backup is gone afterwards — that is what a restore is. If the backup
is older than some approvals, `uv run python manage.py sync_payroll` publishes what payroll is
missing ([D-125](../decisions/D-125-audit-and-sync.md)).

**Rehearse it:** the test suite restores its own test databases from a backup every run (T-427).
On a real installation, restore into a copy now and then and check a few pages.

## On a company server

Docker on one computer is for development. On a server the team chooses where backups go, how
often and how long they are kept (handover, NOT DONE 5). The databases there need four logins
([D-208](../decisions/D-208-change-17-owner-and-app-logins.md)). As the server's administrator, for example:

```sql
CREATE ROLE timesheet_owner LOGIN PASSWORD '…';             -- every password different
CREATE ROLE timesheet_app LOGIN PASSWORD '…';
CREATE ROLE timesheet_payroll_owner LOGIN PASSWORD '…';
CREATE ROLE timesheet_payroll_app LOGIN PASSWORD '…';
CREATE DATABASE timesheet         OWNER timesheet_owner         TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C';
CREATE DATABASE timesheet_payroll OWNER timesheet_payroll_owner TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C';
REVOKE CONNECT ON DATABASE timesheet, timesheet_payroll FROM PUBLIC;
GRANT CONNECT ON DATABASE timesheet TO timesheet_app;
GRANT CONNECT ON DATABASE timesheet_payroll TO timesheet_payroll_app;
```
- The **web process** gets only `DATABASE_URL` and `PAYROLL_DATABASE_URL` (the app logins).
- **Migrations** run as a release step with `TIMESHEET_DB_LOGIN=owner` and
  `DATABASE_OWNER_URL` / `PAYROLL_DATABASE_OWNER_URL`; each migration ends by giving the app
  logins exactly their rights (rows only; the audit log, pay views and pay history may only be
  added to). Nothing else to grant by hand.
- **Backups** run as the owners: the same `manage.py backup_databases` / `restore_databases`
  (with `TIMESHEET_DB_LOGIN=owner`), or `pg_dump -Fc` of both databases with the payroll
  database first, kept together. A restore by hand: stop the app, then for each database, as its
  owner, `pg_restore --no-owner -f - <dump>` piped into
  `psql --single-transaction -c "DROP OWNED BY CURRENT_USER" -f -`, then migrate.
- The owners need no `CREATEDB` there (that is for the tests' own databases in Docker and on
  GitHub), and nobody acts as another login.

## The old SQLite files

Before Change 17 the app ran on two files in the project folder, `db.sqlite3` and
`payroll.sqlite3`, with copies in `backups/` ([D-206](../decisions/D-206-change-17-postgresql-only.md)). The app no longer reads them and
nothing in it moves their data. They may hold the pay and hours you typed while trying the app.

- **Keep them** as an archive as long as you like: Git never commits them, Docker never copies
  them into an image, and Claude Code is not allowed to delete them.
- **Delete them yourself** when you no longer need them (they are plain files: Finder, or `rm`).
  Delete the copies in `backups/` (the `*.sqlite3` files) the same way.
- **Nobody needs them to start:** the demo company is rebuilt in PostgreSQL with
  `docker compose exec web python tasks.py demo`.
