"""Merge a project into another (Change 20, D-219): the one place for it.

HR merges a duplicate — typically one an employee added — into the project it really is. Every
time entry of the merged project moves to the target; nothing else about an entry changes (its
minutes, times, day, task, week, status, approval). Payroll never sees projects, so no payroll
week, adjustment or register changes and nothing is republished. The target also allows every
task the moved entries use. The merged project is kept (never deleted, D-87): inactive, pointing
at the target, its code freed so HR can give it to the target. One audit row says it all.

A week still open in someone's browser that saves the merged project saves to the target
(current_projects, read by the week form).
"""

from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee
from apps.projects.models import Project, Task
from apps.projects.services.codes import audit_id
from apps.timesheets.models import TimeEntry


@dataclass
class MergePlan:
    """What a merge moves (the preview) or moved."""

    source: Project
    target: Project
    entries: int = 0
    minutes: int = 0
    people: list = field(default_factory=list)  # [Employee] by code
    weeks: list = field(default_factory=list)  # [date] Sundays
    tasks_added: list = field(default_factory=list)  # [Task] the target will also allow


def merge_problem(source, target):
    """Why `source` can't be merged into `target`, or ""."""
    if target is None:
        return "Choose the project to merge into."
    if source.pk == target.pk:
        return "A project can't be merged into itself."
    if source.merged_into_id:
        return f'"{source.name}" was already merged into another project.'
    if target.merged_into_id:
        return f'"{target.name}" was merged into another project: choose that one.'
    if not target.active:
        return f'"{target.name}" is closed. Make it active first, or choose another project.'
    return ""


def plan(source, target):
    """The preview: what merging `source` into `target` would move and add."""
    entries = TimeEntry.objects.filter(project=source).select_related("timesheet")
    rows = list(entries.values_list("timesheet__employee", "timesheet__week_start", "minutes"))
    used = set(entries.exclude(task__isnull=True).values_list("task", flat=True))
    allowed = set(target.tasks.values_list("pk", flat=True))
    return MergePlan(
        source=source,
        target=target,
        entries=len(rows),
        minutes=sum(minutes for _, _, minutes in rows),
        people=list(
            Employee.objects.filter(pk__in={r[0] for r in rows}).order_by("employee_code", "pk")
        ),  # fmt: skip
        weeks=sorted({week for _, week, _ in rows}),
        tasks_added=list(Task.objects.filter(pk__in=used - allowed)),
    )


def merge(actor, source, target):
    """Move every entry of `source` to `target` (see the module). Raises ValidationError when
    merge_problem says no. Returns the MergePlan of what moved."""
    from apps.timesheets.services.approvals import lock_person  # builds on this app

    with transaction.atomic():
        locked = Project.objects.select_for_update().filter(pk__in=[source.pk, target.pk])
        locked = {p.pk: p for p in locked.order_by("pk")}
        source, target = locked[source.pk], locked[target.pk]
        if problem := merge_problem(source, target):
            raise ValidationError(problem)
        done = plan(source, target)
        for person in sorted(done.people, key=lambda e: e.pk):  # same order everywhere (D-188)
            lock_person(person)
        done = plan(source, target)  # nobody can change these weeks any more
        moved = list(TimeEntry.objects.filter(project=source).values_list("pk", flat=True))
        before = {"code": source.code, "active": source.active}
        source_id = audit_id(source)
        if done.tasks_added:
            old_tasks = sorted(target.tasks.values_list("code", flat=True))
            target.tasks.add(*done.tasks_added)
            record(
                AuditLog.Action.UPDATE,
                "Project",
                audit_id(target),
                actor=actor,
                before={"tasks": old_tasks},
                after={
                    "tasks": sorted(target.tasks.values_list("code", flat=True)),
                    "merged_from": source_id,
                },
            )
        TimeEntry.objects.filter(pk__in=moved).update(project=target)  # the project only
        source.code, source.active, source.merged_into = None, False, target
        source.save(update_fields=["code", "active", "merged_into"])
        record(
            AuditLog.Action.UPDATE,
            "Project",
            source_id,
            actor=actor,
            before=before,
            after={
                "merged_into": audit_id(target),
                "into_name": target.name,
                "code": None,
                "code_freed": before["code"],
                "active": False,
                "entries": moved,
                "minutes": done.minutes,
                "people": [p.employee_code for p in done.people],
                "weeks": [w.isoformat() for w in done.weeks],
                "tasks_added": [t.code for t in done.tasks_added],
            },
        )
    return done


def current_projects():
    """{str(pk): the project an entry naming it is saved to} — a merged project's entries go to
    the project it was merged into (and on, if that was merged too)."""
    projects = {p.pk: p for p in Project.objects.all()}
    current = {}
    for pk, project in projects.items():
        seen = {pk}
        while project.merged_into_id and project.merged_into_id not in seen:
            seen.add(project.merged_into_id)
            project = projects[project.merged_into_id]
        current[str(pk)] = project
    return current
