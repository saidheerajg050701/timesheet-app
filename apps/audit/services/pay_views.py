"""Record who viewed pay (Change 16, D-202): the one place that writes PayView.

Every page and download that shows a salary, a rate, a cost or payroll hours calls record_view
once, after it has checked that the person may see it and before anything is sent. If the row
can't be written the request fails, so nothing is ever shown without a trace. The row says who,
when, what and whose — never an amount.
"""

from django.utils import timezone

from apps.audit.models import PayView

What = PayView.What
EVERYONE = "Everyone"
# What makes an audit row a pay row: the pay record it points at (D-207), or, on rows from before
# Change 17, the amounts themselves.
PAY_FIELDS = {"pay_record", "annual_salary", "hourly_rate"}


def record_view(
    viewer, what, *, employee=None, people="", projects=(), start=None, end=None, **details
):
    """One row for one page opened or one file downloaded. `people` describes whose data it is
    when it isn't one `employee`; `projects` are Project objects (none = all, where it matters)."""
    return PayView.objects.create(
        viewed_at=timezone.now(),
        viewer=viewer,
        what=what,
        employee=employee,
        people=people[:200],
        projects=", ".join(project.reference for project in projects),
        period_start=start,
        period_end=end,
        details={key: value for key, value in details.items() if value not in (None, "", [], {})},
    )


def shows_pay(audit_row):
    """Does this audit row show pay amounts (a pay change, D-166)?"""
    return any(PAY_FIELDS & set(part) for part in (audit_row.before, audit_row.after) if part)
