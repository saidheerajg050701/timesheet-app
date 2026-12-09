# D-183: Change 15 – copy last week's rows

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 15 (UI-2) – Smooth interactions, Part B (not committed yet)
- **Recorded:** 2026-12-08

## Context

Most people book to the same projects and categories every week and had to add each row again
with "+ Add row". The owner asked for a button that brings last week's rows, and decided
that it copies **rows only, never hours**. It affects FR-8 in the
[requirements](../requirements.md).

## Decision

On the employee's own week, while it can be changed and has **no rows**, and last week has
rows that can be used, the grid offers **Copy last week's rows**
(`views/weeks.py` → `copy_offer`). It is a row action like the others ([D-129](D-129-row-actions.md)): the week as
typed is posted with `row-action=copy`, `grid_rows.copy_last_week` adds the rows and the grid
is drawn again — nothing is saved, and an empty row is never stored.

- **Which rows:** every project + task and every category of the week before
  (`grid_rows.rows_from_week`), in the order they were used.
- **Only rows that could be added today:** the "+ Add row" rule, `grid_rows.target_problem` —
  an active project with one of its allowed, active tasks. Rows that can't are left out and
  named in the grid's status line.
- **Never hours, times or reasons.** The owner's choice: last week's day off or overtime must
  not arrive by accident.
- **Only on an empty week:** the action is refused once the week has a row, so nothing typed
  is ever replaced; the button is gone then.
- **Not in a manager's edit** (Edit directly, the Approvals edit): `row_action(own=False)`
  refuses it.

Part A's safety nets apply unchanged: the copied rows are unsaved changes, the week saves
itself once time is entered ([D-181](D-181-change-15-autosave-on-the-weekly-grid.md)), and with the login expired the button leads to the login
page and back ([D-179](D-179-change-15-pages-without-a-reload.md)).

## Consequences

- **Checked by:** [T-328](../testing.md#t-328), [T-334](../testing.md#t-334)
- **Cited in code:** [`apps/timesheets/services/grid_rows.py`](../../apps/timesheets/services/grid_rows.py), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py), [`apps/timesheets/grid.py`](../../apps/timesheets/grid.py), [`apps/timesheets/templates/timesheets/_grid.html`](../../apps/timesheets/templates/timesheets/_grid.html), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js)
