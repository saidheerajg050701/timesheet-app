# D-214: Change 18 – tasks wait for the start-up

- **Status:** Accepted
- **Area:** Operations
- **From:** Change 18 – import the company's employee file as it is (commit pending)
- **Recorded:** 2026-12-14

## Context

`docker compose exec web python tasks.py demo`, a few seconds after `docker compose up`, failed
with a traceback ("relation compensation_payrecord does not exist"): the web container was still
migrating.

## Decision

- `tasks.py demo`, `reminders` and `reminders-dry-run` first make sure both databases are
  migrated: in Docker (a database address is set) they **wait** — `migrate --check` on both
  databases every two seconds, up to two minutes, saying "The app is still starting; … waits
  until it is ready" — then run; after the wait they stop with one line: "The app is still
  starting …: try again in a moment". On your own computer they migrate first (as the owners).
- `migrate --check` and `--plan` only read, so the app login may run them (D-208).

## Consequences

- **Checked by:** [T-442](../testing.md#t-442)
- **Cited in code:** [`tasks.py`](../../tasks.py), [`apps/directory/management/commands/migrate.py`](../../apps/directory/management/commands/migrate.py)
- **Related decisions:** [D-196](D-196-refactor-r4c-first-day-in-docker.md), [D-206](D-206-change-17-postgresql-only.md), [D-208](D-208-change-17-owner-and-app-logins.md)
