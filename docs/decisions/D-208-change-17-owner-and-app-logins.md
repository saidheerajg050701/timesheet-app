# D-208: Change 17 – an owner and an app login for each database

- **Status:** Accepted
- **Area:** Security
- **From:** Change 17 – PostgreSQL only, secured as in a company (commit pending)
- **Recorded:** 2026-12-14

## Context

Each database had one login ([D-205](D-205-change-16-a-login-for-each-database.md)), which owned the tables: the running app could
create, change or drop tables, and change or delete audit rows. In a company the program that
serves people gets only the rights it needs ("least privilege").

## Decision

**Each database has an OWNER login and an APP login.**

- The **owner** owns the database and its tables: it runs migrations and makes backups
  (`DATABASE_OWNER_URL`, `PAYROLL_DATABASE_OWNER_URL`; used when `TIMESHEET_DB_LOGIN=owner`,
  which `tasks.py migrate`, `backup`, `restore` and the tests set).
- The **app login** is what the app runs with (`DATABASE_URL`, `PAYROLL_DATABASE_URL`): it reads,
  adds, changes and deletes rows — nothing else. In the **audit log, the pay-views log and pay
  records** it may only read and add rows, never change, delete or empty them; it may only read
  the list of migrations; no new, changed or dropped table, and nobody else may create anything
  in the schema.
- **One place sets the rights:** `apps/directory/services/db_logins.py`, after every migrate
  (`post_migrate`), so also in the tests' own databases and after a restore. It is the second
  place with SQL written by hand, beside `locks.py`.
- `migrate` refuses to run with the app login and names `make migrate`. The app warns when a
  database is opened with its owner (`directory.W004`); production settings refuse it and need
  four different users. An old `docker.env` without owner lines keeps working, with the warning.
- **The audit log is only ever added to.** Its time is written with the row
  (`log.build(at=…)`), no longer corrected afterwards; deleting a change request can't empty the
  link on its rows (PROTECT). No row changes.
- `docker/postgres/10-create-databases.sql` makes the four logins in Docker and on GitHub. For
  the tests only, each owner may create databases and act as its app login (`SET ROLE`): **every
  unit and integration test runs with the app login's rights** (tests/conftest.py `app_login`),
  so a rule that needed more fails its test. Browser tests keep the owner, because the tables are
  emptied between them.

## Consequences

- A leaked app password can't alter tables or rewrite the history; the owner passwords are needed
  only where migrations and backups run. On a server: give the web process the app logins only
  ([backup and restore](../runbooks/backup-restore.md#on-a-company-server)).
- **Changes:** [D-205](D-205-change-16-a-login-for-each-database.md) (one login per database), [D-14](D-014-auditlog-actor-becomes-nullable-plus-a-new.md) (audit rows are written once).
- **Checked by:** [T-339](../testing.md#t-339), [T-353](../testing.md#t-353), [T-354](../testing.md#t-354), [T-417](../testing.md#t-417), [T-418](../testing.md#t-418), [T-420](../testing.md#t-420), [T-421](../testing.md#t-421), [T-422](../testing.md#t-422)
- **Cited in code:** [`apps/directory/services/db_logins.py`](../../apps/directory/services/db_logins.py), [`apps/directory/management/commands/migrate.py`](../../apps/directory/management/commands/migrate.py), [`config/settings/databases.py`](../../config/settings/databases.py), [`apps/audit/services/log.py`](../../apps/audit/services/log.py), [`docker/postgres/10-create-databases.sql`](../../docker/postgres/10-create-databases.sql), [`tests/conftest.py`](../../tests/conftest.py)
- **Related decisions:** [D-205](D-205-change-16-a-login-for-each-database.md), [D-206](D-206-change-17-postgresql-only.md), [D-207](D-207-change-17-pay-in-the-payroll-database.md), [D-202](D-202-change-16-who-viewed-pay.md)
