"""When a person's last working day moves (Change 18, D-213).

Hours after the end date are kept but count nowhere (TimeEntry.objects.counted(),
calendar.after_last_day). Setting, moving or clearing an end date — Admin → Deactivate and
Reactivate, or a file — therefore changes which hours count. moved() records that in the audit
log and has payroll publish the person's approved periods again after the main database
commits: a week whose hours changed gets a new version, and one already exported or paid an
adjustment in the next open register, never an edit of an old one (D-118–D-121).
"""

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.payroll.services.publish import republish_after_commit
from apps.timesheets.models import TimeEntry

ENTITY = "HoursAfterLastDay"


def moved(employee, old, new, *, actor=None, system_actor="", at):
    """Call after saving `employee` with end date `new` (it was `old`), inside the same
    transaction. Returns the audit row, or None when no hours change whether they count."""
    if old == new:
        return None
    since = min(day for day in (old, new) if day)
    later = max(old, new) if old and new else None
    entries = TimeEntry.objects.filter(timesheet__employee=employee, work_date__gt=since)
    if later:
        entries = entries.filter(work_date__lte=later)
    affected = list(entries.values_list("work_date", "minutes"))
    if not affected:
        return None
    stopped = new is not None and (old is None or new < old)
    row = record(
        AuditLog.Action.UPDATE,
        ENTITY,
        employee.employee_code,
        actor=actor,
        system_actor=system_actor,
        before={"end_date": old},
        after={
            "end_date": new,
            "counted": not stopped,  # False: the hours stopped counting; True: they count again
            "days": sorted({day for day, _ in affected}),
            "minutes": sum(minutes for _, minutes in affected),
        },
    )
    republish_after_commit(employee, since, actor=actor, system_actor=system_actor, at=at)
    return row


def after_last_day(employees=None):
    """[(employee, [(day, minutes, week status)], minutes)] of everyone with hours after their
    last working day, for HR (Admin → Employees → Hours after last working day)."""
    entries = TimeEntry.objects.after_last_day().select_related("timesheet__employee")
    if employees is not None:
        entries = entries.filter(timesheet__employee__in=employees)
    found = {}
    for entry in entries.order_by("timesheet__employee__employee_code", "work_date", "pk"):
        employee = entry.timesheet.employee
        days = found.setdefault(employee.pk, (employee, {}))[1]
        minutes, status = days.get(entry.work_date, (0, entry.timesheet.status))
        days[entry.work_date] = (minutes + entry.minutes, status)
    return [
        (employee, [(day, m, s) for day, (m, s) in days.items()], sum(m for m, _ in days.values()))
        for employee, days in found.values()
    ]
