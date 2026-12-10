"""Which dates are a pay period payroll can act on (Refactor R4c, D-193).

A date arrives in the address of a payroll page or action. The buttons always send a real pay
period, but an address can be typed by hand, and a register, once finalized, is never deleted
(D-15, D-135). So every action that takes a period checks it here first.
"""

from django.core.exceptions import ValidationError

from apps.payroll.models import PayrollAdjustment, PayrollRegister, PayrollWeek
from apps.payroll.services.adjustments import PERIOD
from apps.timesheets.models import PeriodApproval
from apps.timesheets.services.calendar import current_period, period_ended, period_start_for


def first_period(now):
    """The oldest ended pay period payroll knows about (a week record, an adjustment, a register
    or an approval); with no data at all, the most recent ended period."""
    last = current_period(now) - PERIOD
    known = [
        *PayrollWeek.objects.values_list("period_start", flat=True),
        *PayrollAdjustment.objects.values_list("period_start", flat=True),
        *PayrollRegister.objects.values_list("period_start", flat=True),
        *PeriodApproval.objects.values_list("period_start", flat=True),
    ]
    return min([p for p in known if p <= last and period_start_for(p) == p], default=last)


def period_problem(period_start, now):
    """Why payroll can't act on this date as a pay period, or None when it can: it must be the
    first day of a pay period, the period must have ended, and it can't lie before the first
    period the app has any data for."""
    if period_start_for(period_start) != period_start:
        real = period_start_for(period_start)
        return (
            f"{period_start:%b %-d, %Y} is not the first day of a pay period "
            f"(its period starts on {real:%b %-d, %Y})."
        )
    if not period_ended(period_start, now):
        return "This pay period hasn't ended yet."
    if period_start < first_period(now):
        return "This pay period is before the first one the app has any data for."
    return None


def check_period(period_start, now):
    """Raise ValidationError unless payroll can act on `period_start` (D-193)."""
    problem = period_problem(period_start, now)
    if problem:
        raise ValidationError(problem)
