# D-177: Change 14 – week tiles, Approvals counts and filters, "Waiting for you"

- **Status:** Accepted
- **Area:** UI
- **From:** Change 14 (UI-1) – New visual design, Part A (not committed yet)
- **Recorded:** 2026-12-07

## Context

Change 14 is a redesign with no change in behaviour
([D-176](D-176-change-14-design-system-sidebar-layout-and-dark-mode.md)). The owner allowed
three small additions that show numbers the app already has; none changes a rule, a
permission or who can approve what. They affect FR-5, FR-7 and FR-8 in the
[requirements](../requirements.md).

## Decision

**Weekly grid (the employee's own week).** Today's column is highlighted and marked "Today":
the day in company time, only when it is in the week shown
(`apps/timesheets/views/weeks.py` → `today_column`; the table carries `data-today="0…6"`,
0 = Sunday, so rows added or changed on the page keep it). Under the grid four tiles show
**Hours worked** (of the expected hours), **Leave**, **Break (unpaid)** and **Status**: the
same `summarize()` result as the Day summary's Week column, in the same `h:mm` form, refreshed
together with it while typing. The manager's views of a week are unchanged.

**Approvals.** Four count tiles and five filter tabs, all from the rows the page already shows
(`approvals.list_summary(rows, overdue)` and `PeriodRow.filters`):
- **Team members**: everyone in the list for the pay period.
- **Ready to approve** / tab **Ready**: can be approved or rejected now (`can_decide`) with no
  locked week to confirm. An open change request or a reopened week is not ready.
- **Locked** / tab **Locked**: not approved yet and a required week is locked (never submitted).
- **Overdue**: not approved although the approval deadline has passed (D-133); 0 before it.
- Tabs **Change requested** (an open change request on a week) and **Overtime** (the overtime
  flag); **All** shows everyone.
The tabs only show or hide rows already on the page
(`apps/timesheets/static/timesheets/approvals.js`); nothing is asked from the server. A row
that gets hidden is unticked, so "Bulk approve selected" acts only on rows on screen. When an
approver may approve, reject or bulk approve is still `decision_blockers` / `can_bulk` alone
(D-63, D-139).

**Dashboard: "Waiting for you"**, for people who approve others (managers, and admins for
people with no manager) — `apps/timesheets/services/pending.py` → `waiting_for(viewer, now)`:
- **Approvals**: everyone the viewer approves (`approvable_employees`, `must_be_approved`) who
  is not approved yet, counted once per finished pay period, over the periods the Approvals
  picker offers (`calendar.recent_periods`) whose last day has passed — from the first period
  the app has a timesheet or an approval for (`first_known_period`; periods from before the app
  was in use never wait). This is the same idea as the start of payroll's period list
  (D-138), but separate code reading different data: payroll's list starts at the oldest
  payroll record, adjustment, register or approval (`register.ended_periods`); the tile
  starts at the oldest timesheet or approval. The two can start at different periods; that
  only affects the number on the tile, never payroll's list. The period in progress never
  counts. The tile links to Approvals at the oldest period with someone waiting.
- **Change requests**: the open requests in their inbox (`changes.open_request_count`), linking
  to Change requests.
Employees who approve nobody don't get the tile.

## Consequences

- **Checked by:** [T-301](../testing.md#t-301), [T-302](../testing.md#t-302), [T-303](../testing.md#t-303), [T-304](../testing.md#t-304), [T-307](../testing.md#t-307)
- **Cited in code:** [`apps/analytics/templates/analytics/dashboard.html`](../../apps/analytics/templates/analytics/dashboard.html), [`apps/analytics/views/dashboard.py`](../../apps/analytics/views/dashboard.py), [`apps/timesheets/services/approvals.py`](../../apps/timesheets/services/approvals.py), [`apps/timesheets/services/pending.py`](../../apps/timesheets/services/pending.py), [`apps/timesheets/static/timesheets/approvals.js`](../../apps/timesheets/static/timesheets/approvals.js), [`apps/timesheets/templates/timesheets/_grid.html`](../../apps/timesheets/templates/timesheets/_grid.html), [`apps/timesheets/templates/timesheets/_summary.html`](../../apps/timesheets/templates/timesheets/_summary.html), [`apps/timesheets/templates/timesheets/approvals.html`](../../apps/timesheets/templates/timesheets/approvals.html), [`apps/timesheets/views/approvals.py`](../../apps/timesheets/views/approvals.py), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py), [`static/css/theme.css`](../../static/css/theme.css)
