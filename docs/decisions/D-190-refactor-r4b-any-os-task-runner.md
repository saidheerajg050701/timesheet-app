# D-190: Refactor R4b – runs on any operating system: tasks.py, line endings, one reminder command

- **Status:** Accepted
- **Area:** Tooling
- **From:** Refactor R4b – PostgreSQL, Docker and "runs on any OS", Part B (not committed yet)
- **Recorded:** 2026-12-09

## Context

Everyday commands were `make` targets and bash scripts, the set-up notes assumed a Mac, and the
Friday reminder was scheduled with macOS's launchd. A developer on Windows, macOS or Linux
should need only Git and Docker, and nothing in the main path may depend on `make`, a Unix
shell or a macOS-only tool.

## Decision

**`tasks.py`** (project root, standard library only) offers every Makefile task under the same
name, plus `demo`, `secret-key` and `docker-start`: `uv run python tasks.py <task>`, or
`docker compose exec web python tasks.py <task>`. It runs each command with the Python that
runs it and never through a shell. `test` runs the steps of `scripts/test_all.sh` in the same
order. The Makefile and the bash scripts stay for macOS and Linux; T-354 keeps the three in
step (same task names; same test steps).

**Line endings:** `.gitattributes` checks every text file out with Unix line endings on every
system (`* text=auto eol=lf`), so shell scripts, container files and templates are the same
bytes everywhere.

**No Mac-only tool in the main path.** `scripts/doctor.sh` and
`scripts/launchd/com.timesheet.reminders.plist` remain as optional conveniences for macOS (and
Linux, for doctor.sh). The README has three quick starts: Docker on any system; macOS or Linux
without Docker; Windows notes. Running without Docker on Windows is not tested.

**The Friday reminder is one command any scheduler can call:**
`python manage.py send_timesheet_reminders --scheduled` (it decides itself whether it is time,
and sends to each person at most once a week, [D-175](D-175-change-13-email-notifications-local-only.md)).
The README shows it for cron, Windows Task Scheduler and Docker. No scheduler service is added;
the team chooses one.

**The command palette** (a fix asked for with this change, see [D-185](D-185-change-15-command-palette.md)):
when it is opened again, the last search's results are cleared at once, so they are never
shown — or opened with Enter — while the new answer is on its way.

## Consequences

- **Checked by:** [T-352](../testing.md#t-352), [T-354](../testing.md#t-354), [T-355](../testing.md#t-355), [T-356](../testing.md#t-356)
- **Cited in code:** [`tasks.py`](../../tasks.py), [`.gitattributes`](../../.gitattributes), [`Makefile`](../../Makefile), [`scripts/test_all.sh`](../../scripts/test_all.sh), [`static/js/palette.js`](../../static/js/palette.js)
- **Related decisions:** [D-01](D-001-test-all-sh.md), [D-173](D-173-refactor-r1-the-code-layout.md), [D-185](D-185-change-15-command-palette.md), [D-189](D-189-refactor-r4b-docker-for-local-development.md)
