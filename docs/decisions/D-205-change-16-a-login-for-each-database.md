# D-205: Change 16 – a login for each database

- **Status:** Accepted
- **Area:** Architecture
- **From:** Change 16 – ready for real data, Part C (`5274f9e`)
- **Recorded:** 2026-12-10

## Context

The main and the payroll database were opened with the same database user, so one password opened
both.

## Decision

On PostgreSQL **each database has its own user and password**, and neither user can open the
other's database. `docker/postgres/10-create-databases.sql` sets that up in Docker and in GitHub's
tests; `docs/handover.md` has the commands for a server. The container's administrator only makes
the two. The app warns (`directory.W003`) when both addresses use one user, and the production
settings refuse to start.

**What it protects, and what not.** The payroll database holds approved hours and registers.
Salaries, hourly rates and the audit rows of pay changes are in the **main** database
([D-166](D-166-employee-pay-is-history.md)). The owner was asked and decided to separate the logins now and leave salaries where
they are; moving them behind the payroll login would be a change of its own. The app needs both
logins to work, so this protects against a leaked database password, not against someone who
controls the app's server.

SQLite is unchanged: files have no users.

## Consequences

- A Docker set-up from before keeps working with one login and shows the warning. To get the two
  logins, copy the database lines from `docker.env.example` into `docker.env` and start over with
  empty databases (`docs/runbooks/docker.md`).
- **Checked by:** [T-339](../testing.md#t-339), [T-353](../testing.md#t-353), [T-417](../testing.md#t-417), [T-418](../testing.md#t-418)
- **Cited in code:** [`docker/postgres/10-create-databases.sql`](../../docker/postgres/10-create-databases.sql), [`apps/directory/checks.py`](../../apps/directory/checks.py), [`config/settings/production.py`](../../config/settings/production.py), [`docker.env.example`](../../docker.env.example)
- **Related decisions:** [D-188](D-188-refactor-r4b-postgresql-support.md), [D-189](D-189-refactor-r4b-docker-for-local-development.md), [D-166](D-166-employee-pay-is-history.md)

## Changed by Change 17

[D-207](D-207-change-17-pay-in-the-payroll-database.md) moved salaries, rates and pay history into the payroll database; [D-208](D-208-change-17-owner-and-app-logins.md) gives each database an owner and an app login.
