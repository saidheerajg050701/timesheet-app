# D-193: Refactor R4c – payroll acts only on a real, ended pay period

- **Status:** Accepted
- **Area:** Payroll
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

The buttons of the Payroll pages always send a real pay period. An address typed by hand could
send any date: the review finalized a made-up "period" starting on a Wednesday in 2015, before
anyone was hired. Nobody had to be approved, so it was READY, and a register was saved — for
good, because registers are never deleted ([D-135](D-135-finalize-export-mark-as-paid-downloads.md)) — and the Payroll page then listed some 300
pay periods back to 2015. Only someone with the payroll or admin role could do it.

## Decision

**One rule, in the service layer** (`apps/payroll/services/register/periods.py`):
`period_problem(date, now)` / `check_period`. Payroll can act on a date only when

1. it is the first day of a pay period (`calendar.period_start_for`),
2. that period has ended, and
3. it is not before the first period the app has any data for (`first_period`: the oldest
   period with a week record, an adjustment, a register or an approval; with no data at all,
   the most recent ended period).

**Where it is checked.** `register.finalize` checks it first and raises a `ValidationError`
with a plain message; nothing is saved, no batch number is used, no audit row is written.
`register.mark_paid` answers with a message, not a crash, when the date has no finalized
register. The register page keeps sending a mid-period date to its period, and answers 404 for
a period that has not ended or lies before the first one; the two register downloads and Mark
as paid were already 404 without a register. A refused Finalize returns to the Payroll list.
`ended_periods` (the Payroll list) starts at the same `first_period`, so a date that is not a
pay period can never stretch the list. `export.export_period` (kept only to build "before
registers" test data) creates nothing for a period without records, so it needed no change.

**Existing data.** A register saved this way before this change stays (nothing is deleted);
`docs/runbooks/payroll-run.md` has a read-only command that lists one, should there be any.

## Consequences

- **Checked by:** [T-359](../testing.md#t-359), [T-360](../testing.md#t-360)
- **Cited in code:** [`apps/payroll/services/register/periods.py`](../../apps/payroll/services/register/periods.py), [`apps/payroll/services/register/actions.py`](../../apps/payroll/services/register/actions.py), [`apps/payroll/services/register/state.py`](../../apps/payroll/services/register/state.py), [`apps/payroll/views.py`](../../apps/payroll/views.py)
- **Related decisions:** [D-135](D-135-finalize-export-mark-as-paid-downloads.md), [D-113](D-113-pay-periods.md), [D-142](D-142-the-register-waits-for-everyone.md), [D-15](D-015-append-only-means-snapshot-and-hours-fields.md)
