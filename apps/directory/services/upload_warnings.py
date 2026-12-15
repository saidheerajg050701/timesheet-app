"""Warnings before an upload is confirmed (Change 22, D-233): the one place that says what a
big change is.

The check runs the import and undoes it (data_import.check); inside that step this measures the
data before and after, so the warnings say what the file really does, not what it looks like:

- people: more than UPLOAD_WARNING_PERCENT % of the active people end their employment, or a
  manager who has people now has nobody reporting to them;
- projects and tasks: one with logged hours (counted, D-213) is closed, or more than
  UPLOAD_WARNING_PERCENT % of them get a different code.

Teams and pay have no warnings (the owner's choice for pay). Never an amount in a warning. A
file with warnings is imported only when HR ticks "I have checked this" (data_import.confirm).
"""

from django.conf import settings
from django.db.models import Sum

from apps.directory.models import Employee
from apps.projects.models import Project, Task
from apps.timesheets.models import TimeEntry


def _people():
    active = Employee.objects.filter(status=Employee.Status.ACTIVE)
    reports = {}
    for code, manager in active.exclude(manager__isnull=True).values_list(
        "employee_code", "manager__employee_code"
    ):
        reports.setdefault(manager, set()).add(code)
    names = {e.employee_code: f"{e.first_name} {e.last_name}" for e in Employee.objects.all()}
    return {"active": set(active.values_list("employee_code", flat=True)), "reports": reports,
            "names": names}  # fmt: skip


def _logged(by):
    rows = TimeEntry.objects.counted().filter(**{f"{by}__isnull": False}).values(by)
    return {r[by]: r["minutes"] for r in rows.annotate(minutes=Sum("minutes"))}


def _coded(model, by):
    """{id: (code, active, how it is named)} of every unmerged project or task, and its hours."""
    items = model.objects.filter(merged_into__isnull=True)
    return {
        "items": {item.pk: (item.code, item.active, str(item)) for item in items},
        "minutes": _logged(by),
    }


MEASURES = {
    "employees": _people,
    "projects": lambda: _coded(Project, "project"),
    "tasks": lambda: _coded(Task, "task"),
}


def measure(kind):
    """What the warnings of this kind compare; None for a kind without warnings."""
    how = MEASURES.get(kind)
    return how() if how else None


def _over(part, whole):
    """More than UPLOAD_WARNING_PERCENT % of `whole`?"""
    return whole > 0 and part * 100 > settings.UPLOAD_WARNING_PERCENT * whole


def _percent(part, whole):
    return round(part * 100 / whole)


def _hours(minutes):
    return f"{minutes / 60:,.2f}"


def warnings(kind, before, after):
    """The texts shown before confirming; [] when nothing is big."""
    if before is None:
        return []
    if kind == "employees":
        return _people_warnings(before, after)
    return _coded_warnings(kind, before, after)


def _people_warnings(before, after):
    found = []
    ending = before["active"] - after["active"]
    total = len(before["active"])
    if _over(len(ending), total):
        found.append(
            f"{len(ending)} of the {total} active people ({_percent(len(ending), total)} %) would "
            "end their employment."
        )
    for manager, people in sorted(before["reports"].items()):
        if people and not after["reports"].get(manager):
            found.append(
                f"{manager} {before['names'].get(manager, '')} would have nobody reporting to "
                f"them ({len(people)} now)."
            )
    return found


def _coded_warnings(kind, before, after):
    found = []
    old, new = before["items"], after["items"]
    for pk, (_, active, label) in sorted(old.items(), key=lambda item: item[1][2]):
        minutes = before["minutes"].get(pk, 0)
        if active and pk in new and not new[pk][1] and minutes:
            found.append(f"{label} would be closed; it has {_hours(minutes)} hours logged.")
    recoded = [pk for pk, (code, _, _) in old.items() if pk in new and new[pk][0] != code]
    if _over(len(recoded), len(old)):
        found.append(
            f"{len(recoded)} of the {len(old)} {kind} ({_percent(len(recoded), len(old))} %) "
            "would get a different code."
        )
    return found
