# D-194: Refactor R4c – a week handed to a service always starts on Sunday

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

Weeks are identified by their Sunday ([D-111](D-111-weeks-run-sunday-saturday.md)). The Unlock button on the Approvals page sends
the week in the form, and the server used it as sent: the review unlocked a "week" starting on
a Wednesday for one of a manager's own people. A hidden timesheet, a change request, an audit
row and an email resulted. Only the person's approver could do it, and only with a request
written by hand.

## Decision

`calendar.check_week_start(date)` raises a `ValidationError` unless the date is a Sunday. Every
service that is handed a week calls it before anything else: `changes.unlock_from_approvals`,
`changes.raise_request`, `weeks.save_week` and `weeks.autosave_week`. The Approvals page also
refuses an Unlock for a week that is not one of the two weeks of the period in its address.

**The other places a week arrives were checked and were already safe:** the employee's own
week pages and their row actions go through `views/weeks._own_week`, which turns any date into
its Sunday; the Approvals week editors accept only the period's two weeks (`_approval_week`);
the team member's week page redirects to the Sunday; a change request's editors use the week of
the request itself. They now have the service check behind them as well.

## Consequences

- **Checked by:** [T-361](../testing.md#t-361), [T-362](../testing.md#t-362)
- **Cited in code:** [`apps/timesheets/services/calendar.py`](../../apps/timesheets/services/calendar.py), [`apps/timesheets/services/changes.py`](../../apps/timesheets/services/changes.py), [`apps/timesheets/services/weeks.py`](../../apps/timesheets/services/weeks.py), [`apps/timesheets/views/approvals.py`](../../apps/timesheets/views/approvals.py)
- **Related decisions:** [D-111](D-111-weeks-run-sunday-saturday.md), [D-59](D-059-unlock-on-the-approvals-page-reuses-phase.md), [D-129](D-129-row-actions.md)
