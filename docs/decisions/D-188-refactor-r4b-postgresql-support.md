# D-188: Refactor R4b – the app runs on PostgreSQL as well as SQLite

- **Status:** Accepted
- **Area:** Architecture
- **From:** Refactor R4b – PostgreSQL, Docker and "runs on any OS", Part A (`e3d3884`)
- **Recorded:** 2026-12-09

## Context

The app was built and used on two SQLite files (`db.sqlite3`, `payroll.sqlite3`). It is being
handed to a team that will run it on a server, where PostgreSQL is the usual choice. The owner
asked for PostgreSQL support with **no change in behaviour, pages, numbers, permissions, URLs,
downloads or emails**, with SQLite still working exactly as before, and for everything that
behaves differently on PostgreSQL to be found, fixed and listed.

## Decision

**Which database.** `config/settings/databases.py` (`two_databases`) decides: with neither
`DATABASE_URL` nor `PAYROLL_DATABASE_URL` in the environment, the two SQLite files, as always;
with both, the two PostgreSQL databases they name (driver: `psycopg` 3). Only one of them, or
the same database twice, is refused at start-up: main and payroll data never end up on
different kinds of database, or in one database, by accident. The design is unchanged: two
databases, the same router (`apps/payroll/routers.py`), no foreign key and no transaction
across them, payroll records append-only in Python ([D-15](D-015-append-only-means-snapshot-and-hours-fields.md)).

**Sort order.** The PostgreSQL databases are created in **"C" order** (`LC_COLLATE 'C'`), which
sorts text by its characters' codes, as SQLite and Python's `sorted()` do. Otherwise names
would sort differently (`de Souza` / `Dean`, lower-case project codes), and a pay register,
which is sorted by Python while READY and by the database once finalized, could change order
when it is finalized. `migrate` and `check --database` warn (`directory.W002`) when a
PostgreSQL database is in another order.

**What differed on PostgreSQL, and what was done.**

| Found | Decision |
|---|---|
| The audit log's `entity_id` was 40 characters wide but receives emails (≤ 254) and team names (≤ 100). SQLite kept longer values; PostgreSQL refuses them. | Migration `audit/0004_widen_entity_id`: 254 wide. Nothing stored changes. |
| The CSV employee import never checked lengths: a crash on PostgreSQL. | A value longer than its column is a line error ("Line 3: first_name is longer than 60 characters."), on every database; nothing is imported. |
| Rows without a start time (leave) sort first on SQLite and last on PostgreSQL. | The order is stated: `TimeEntry.BY_START_TIME` (empty first), used by the week's rows, "Copy last week's rows", the report's detail and the Admin. |
| Lists ordered by name had no unique last key: people with equal names could swap places between requests on PostgreSQL. | A unique last key (`pk`) on those orderings. Today's order on SQLite is kept. |
| `select_for_update` does nothing on SQLite and is a real row lock on PostgreSQL; approve/reject and save/submit locked the period approval and the timesheets in opposite orders (a possible deadlock). | `approvals.lock_person(employee)` is taken first by everything that changes one person's weeks or period approval: one order, no deadlock. It is `FOR NO KEY UPDATE`, so rows that merely point at the person (audit rows by that actor) are not held up. |
| SQLite lets one transaction write to the payroll database at a time; the payroll rules ("already finalized?", "next EXP- number", "already paid?") read and then write in one transaction. On PostgreSQL two could pass the same check side by side. | `apps/payroll/services/locks.py` → `one_writer()`, first in every `transaction.atomic(using="payroll")`: a PostgreSQL advisory lock held to the end of the transaction. The only vendor-specific SQL in the app. |
| PostgreSQL can't store a NUL character in text; a search or save carrying one would crash. | `NoNulCharactersMiddleware`: such a request is refused with 400 on every database. No keyboard types it. |
| `backup_db` copies SQLite files. | On PostgreSQL it stops with one message naming `pg_dump`. PostgreSQL backups are the team's decision (handover: NOT DONE). |
| A table whose statistics say "empty" and that is then filled and read inside one transaction can get a very slow query plan. Seen only in tests (rows written and read in one transaction). | Tests that write a large company call `refresh_statistics()` (`ANALYZE`). In real use PostgreSQL refreshes statistics by itself; after a bulk load (e.g. `seed_demo --large`) run `ANALYZE` or wait a minute. |

**Known, accepted differences** (no page, number or rule depends on them): searches match
accented letters case-insensitively on PostgreSQL and only ASCII on SQLite; the read-only Admin
shows JSON keys of audit rows in PostgreSQL's own order; whole-number fields have PostgreSQL's
smaller limits (a task's sort order ≤ 32767).

**Not done** (the team's decisions): moving existing SQLite data to PostgreSQL (after any copy,
sequences must be reset with `sqlsequencereset`), PostgreSQL backups, production settings.

**Tests.** `scripts/test_all.sh` runs on whichever database the environment names; every test
must pass on both. Browser tests never share a database connection with the test server: on
SQLite they use throwaway database files, not Django's in-memory databases (T-343).

## Consequences

- **Checked by:** [T-342](../testing.md#t-342), [T-343](../testing.md#t-343), [T-344](../testing.md#t-344), [T-345](../testing.md#t-345), [T-346](../testing.md#t-346), [T-347](../testing.md#t-347), [T-348](../testing.md#t-348), [T-349](../testing.md#t-349), [T-350](../testing.md#t-350), [T-351](../testing.md#t-351)
- **Cited in code:** [`config/settings/databases.py`](../../config/settings/databases.py), [`apps/payroll/services/locks.py`](../../apps/payroll/services/locks.py), [`apps/timesheets/services/approvals.py`](../../apps/timesheets/services/approvals.py), [`apps/directory/checks.py`](../../apps/directory/checks.py), [`apps/directory/middleware.py`](../../apps/directory/middleware.py), [`apps/audit/models.py`](../../apps/audit/models.py), [`apps/timesheets/models.py`](../../apps/timesheets/models.py), [`apps/directory/management/commands/backup_db.py`](../../apps/directory/management/commands/backup_db.py)
- **Related decisions:** [D-15](D-015-append-only-means-snapshot-and-hours-fields.md), [D-72](D-072-backup-db-copies-both-databases-with-sqlite.md), [D-173](D-173-refactor-r1-the-code-layout.md)

## Changed by Change 17

[D-206](D-206-change-17-postgresql-only.md): PostgreSQL only — no SQLite any more.
