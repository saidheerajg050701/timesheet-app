# D-204: Change 16 – no demo company next to real data

- **Status:** Accepted
- **Area:** Data
- **From:** Change 16 – ready for real data, Part C (commit pending)
- **Recorded:** 2026-12-10

## Context

`seed_demo` looked only for employees, projects and timesheets in the main database. With a team
or payroll records alone it would have built fifty invented people, all with one password, next
to real data.

## Decision

`apps/directory/services/demo/guard.py: check_demo_allowed` is called first by `seed_demo`, whoever calls it:

- It refuses when **any table of the app has a row, in either database**, and names what it found.
  The default tasks every new app has, and the counting of reset requests, are not data.
- It refuses **always when `DEMO_ALLOWED` is off**. The production settings turn it off; it is not
  read from the environment, so no settings file can turn it on by accident.

The other way round, the import pages ([D-203](D-203-change-16-real-data-import.md)) warn when the app holds the demo company. They
don't refuse, so the team can try made-up files there.

## Consequences

- **Checked by:** [T-416](../testing.md#t-416)
- **Cited in code:** [`apps/directory/services/demo/guard.py`](../../apps/directory/services/demo/guard.py), [`apps/directory/services/demo/__init__.py`](../../apps/directory/services/demo/__init__.py), [`config/settings/base.py`](../../config/settings/base.py), [`config/settings/production.py`](../../config/settings/production.py)
- **Related decisions:** [D-146](D-146-seed-demo-refuses-the-example-demo-password.md)
