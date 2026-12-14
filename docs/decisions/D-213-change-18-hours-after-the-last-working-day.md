# D-213: Change 18 – hours after the last working day count nowhere

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 18 – import the company's employee file as it is (commit pending)
- **Recorded:** 2026-12-14

## Context

An end date can arrive after the person already entered hours for later days — from a file, or
from HR. Admin → Deactivate refused such a date ("has time entries up to …"); the import didn't
look. The owner decided: those hours must not count, but must not be deleted either.

## Decision

- **One rule:** a day after the employee's end date doesn't count — `calendar.after_last_day`,
  and `TimeEntry.objects.counted()` / `after_last_day()` in the database. Every total uses it:
  the weekly grid and the list of weeks, summaries, approvals and overtime, the payroll
  snapshot, Reports → Project hours, Project budget and costs, dashboard and team analytics,
  and the emails' totals.
- **Kept, marked, never deleted:** in the grid those day columns say "After last working day",
  can't be opened and stay out of the totals, on the page and in the browser. A save or autosave
  keeps their hours exactly as saved; a change there is refused ("can't be added or changed …
  reload the week"). "Copy to other weekdays" skips them.
- **Approvals:** a week or period wholly after the last working day is no longer required.
- **When the end date is set, moved or cleared** (Deactivate, Reactivate, a file):
  `last_day.moved` writes one audit row ("HoursAfterLastDay": the old and new date, whether the
  hours stopped or started counting again, the days and minutes) and, after the main commit,
  payroll publishes the person's approved periods again with `recheck_from` that date. Only weeks
  whose hours changed get a new version; one already exported or paid gets the usual adjustment
  in the next open register — an old register is never edited (D-118–D-121). A later change of
  someone's weekly hours never re-prices published weeks. `sync_payroll` re-checks the same
  weeks from the audit rows, in case the after-commit step failed.
- **Admin → Deactivate** accepts an end date before the person's last hours.
- **For HR:** Admin → Employees → *Hours after last working day* lists each person, last day,
  days, hours and the week's status; the person's page and the import preview say it too.
- If the end date changes later, the hours count again where it now allows, automatically.

## Consequences

- **Changes:** [D-90](D-090-deactivate.md) (the "time entries up to" refusal), [D-19](D-019-add-employee-end-date-nullable-set-on.md) (entries after the end date can exist).
- **Checked by:** [T-68](../testing.md#t-68), [T-138](../testing.md#t-138), [T-329](../testing.md#t-329), [T-438](../testing.md#t-438), [T-439](../testing.md#t-439), [T-440](../testing.md#t-440), [T-441](../testing.md#t-441), [T-444](../testing.md#t-444)
- **Cited in code:** [`apps/timesheets/services/calendar.py`](../../apps/timesheets/services/calendar.py), [`apps/timesheets/models.py`](../../apps/timesheets/models.py), [`apps/timesheets/services/last_day.py`](../../apps/timesheets/services/last_day.py), [`apps/timesheets/services/validation.py`](../../apps/timesheets/services/validation.py), [`apps/payroll/services/publish.py`](../../apps/payroll/services/publish.py), [`apps/timesheets/grid.py`](../../apps/timesheets/grid.py)
- **Related decisions:** [D-19](D-019-add-employee-end-date-nullable-set-on.md), [D-90](D-090-deactivate.md), [D-118](D-118-settled-weeks.md), [D-212](D-212-change-18-leavers-from-a-file.md)
