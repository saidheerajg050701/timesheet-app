"""What changed in a week, for the approver's and the employee's emails (D-175).

Hours before → after per day and per row, from two lists of entry rows as the audit stores them
(timesheets/services/weeks.py → entries_snapshot). Break counts as entered here: the summary
shows what was typed, not what is paid.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from types import SimpleNamespace

from django.conf import settings

from apps.audit.models import AuditLog
from apps.projects.services.tasks import charge_code
from apps.timesheets.models import PeriodApproval
from apps.timesheets.services.calendar import pay_period_for
from apps.timesheets.services.validation import CATEGORY_LABELS


@dataclass(frozen=True)
class Change:
    label: str
    before: int  # minutes
    after: int


@dataclass
class WeekChanges:
    days: list = field(default_factory=list)
    rows: list = field(default_factory=list)

    @property
    def unchanged(self):
        return not self.days and not self.rows


def row_label(row):
    """ "I-001-DEV" for project work (tasks.charge_code), else the category, e.g. "Meetings".
    A project or task without a code: "Website (Code pending) · DEV", "I-001 · Data migration
    (Code pending)" (D-220, D-226), never a made-up code."""
    if row.get("code_pending") or row.get("task_code_pending"):
        return f"{row['project']} · {row['task']}" if row["task"] else row["project"]
    if row["project"]:
        task = SimpleNamespace(code=row["task"]) if row["task"] else None
        return charge_code(SimpleNamespace(code=row["project"]), task)
    return CATEGORY_LABELS.get(row["category"], row["category"])


def compare(before, after):
    """The days and rows whose hours differ, in date / first-seen order."""
    return WeekChanges(
        days=[
            Change(f"{date.fromisoformat(day):%a %b %-d}", *minutes)
            for day, minutes in sorted(_totals(before, after, lambda r: r["work_date"]))
        ],
        rows=[Change(label, *minutes) for label, minutes in _totals(before, after, row_label)],
    )


def _totals(before, after, key):
    """[(key, (before minutes, after minutes))] for the keys whose totals differ."""
    sums = defaultdict(lambda: [0, 0])
    for side, rows in enumerate((before, after)):
        for row in rows:
            sums[key(row)][side] += row["minutes"]
    return [(k, tuple(v)) for k, v in sums.items() if v[0] != v[1]]


@dataclass
class Reopening:
    """Why a resubmitted week had been reopened, and its rows at that moment."""

    by_rejection: bool
    who: object  # the approver (Employee) who unlocked or rejected
    reason: str  # the change request's reason, or the rejection comment
    note: str  # the approver's note when unlocking a change request
    entries_then: list | None  # None: not edited since it was reopened


def reopening(sheet):
    """The latest unlock of this week or rejection of its period (audit trail, D-51), or None.

    The week's rows when it was reopened are the `before` of the first edit the employee saved
    afterwards (D-51 records every changed save of a reopened week); no such edit, no change.
    """
    period_start = pay_period_for(sheet.week_start, settings.PAY_PERIOD_ANCHOR)[0]
    approval = PeriodApproval.objects.filter(
        employee=sheet.employee, period_start=period_start
    ).first()
    unlock = (
        AuditLog.objects.filter(
            action=AuditLog.Action.UNLOCK, entity_type="Timesheet", entity_id=str(sheet.pk)
        )
        .select_related("actor", "change_request")
        .order_by("-pk")
        .first()
    )
    reject = None
    if approval is not None:
        reject = (
            AuditLog.objects.filter(
                action=AuditLog.Action.REJECT,
                entity_type="PeriodApproval",
                entity_id=str(approval.pk),
            )
            .select_related("actor")
            .order_by("-pk")
            .first()
        )
    row = max((r for r in (unlock, reject) if r is not None), key=lambda r: r.pk, default=None)
    if row is None:
        return None
    first_edit = (
        AuditLog.objects.filter(
            action=AuditLog.Action.UPDATE,
            entity_type="Timesheet",
            entity_id=str(sheet.pk),
            actor=sheet.employee,
            pk__gt=row.pk,
        )
        .order_by("pk")
        .first()
    )
    entries_then = (first_edit.before or {}).get("entries") if first_edit else None
    if row is reject:
        return Reopening(True, row.actor, (row.after or {}).get("comment", ""), "", entries_then)
    request = row.change_request
    return Reopening(
        False,
        row.actor,
        request.reason if request else "",
        request.resolution if request else "",
        entries_then,
    )
