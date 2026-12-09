# D-184: Change 15 – fill across: one day's time to the other weekdays

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 15 (UI-2) – Smooth interactions, Part B (not committed yet)
- **Recorded:** 2026-12-08

## Context

A regular week repeats the same hours on each weekday; every day had to be typed. The owner
asked to copy one day's entry to the other weekdays, Monday to Friday, skipping days that
already have time, with the usual checks — and decided that a day counts as "already having
time" **only where the copy would clash**. It affects FR-8 in the
[requirements](../requirements.md).

## Decision

Every day box of an editable grid has **Copy to other weekdays**. It is a row action
([D-129](D-129-row-actions.md)): the week as typed is posted with `row-action=fill` and the day; `grid_rows.fill_across`
adds the copies and the grid is drawn again with a status line that names the days filled and
skipped ("Copied to Tue, Thu and Fri. Skipped Wed (it would overlap other time that day).").

- **What is copied:** all the slots of that row on that day — start and end times (or leave
  hours) and reasons.
- **Where to:** the week's other weekdays, Monday to Friday (`calendar.working_days`); never
  Saturday or Sunday, though the day copied from may be one of them.
- **A day is skipped when** the row already has time on it, or when the copy would break an
  entry rule on that day: an overlap with other time, more than 24 hours, a day the person
  isn't employed. That is decided by `validation.validate_entries` — the rule used when
  saving — run on that day's entries with and without the copy; the rule is not written twice.
- **Needs time on the day:** an empty day, or a day whose time can't be read, is refused with
  a message in the day's box.
- **Nothing is saved by it.** Saving applies every rule as always. On the employee's own week
  the autosave then saves it ([D-181](D-181-change-15-autosave-on-the-weekly-grid.md)); in a manager's edit (where the button works the same,
  for the employee whose week it is) nothing is saved until the manager saves.

## Consequences

- **Checked by:** [T-329](../testing.md#t-329), [T-330](../testing.md#t-330), [T-335](../testing.md#t-335)
- **Cited in code:** [`apps/timesheets/services/grid_rows.py`](../../apps/timesheets/services/grid_rows.py), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py), [`apps/timesheets/grid.py`](../../apps/timesheets/grid.py), [`apps/timesheets/templates/timesheets/_grid_row.html`](../../apps/timesheets/templates/timesheets/_grid_row.html), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js)
