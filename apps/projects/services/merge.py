"""Merge a project into another (Change 20, D-219), or a task into another (Change 21, D-225):
the one place for both.

HR merges a duplicate — typically one an employee added — into the project it really is. Every
time entry of the merged project moves to the target; nothing else about an entry changes (its
minutes, times, day, task, week, status, approval). Payroll never sees projects, so no payroll
week, adjustment or register changes and nothing is republished. The target also allows every
task the moved entries use. The merged project is kept (never deleted, D-87): inactive, pointing
at the target, its code freed so HR can give it to the target. One audit row says it all.

A week still open in someone's browser that saves the merged project saves to the target
(current_projects, read by the week form).

A task merge is the same for tasks (merge_task): every entry of the duplicate task moves to the
target task — only the task changes; every project that allowed the duplicate, or has entries
with it, also allows the target; the duplicate is closed, points at the target, its code is freed
and it leaves the projects' lists. An open week that saves it saves the target
(tasks.task_reader).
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


def _lock(model, source, target):
    """Both items, locked in the same order everywhere (D-188)."""
    locked = model.objects.select_for_update().filter(pk__in=[source.pk, target.pk])
    locked = {item.pk: item for item in locked.order_by("pk")}
    return locked[source.pk], locked[target.pk]


def _lock_people(people):
    from apps.timesheets.services.approvals import lock_person  # builds on this app

    for person in sorted(people, key=lambda e: e.pk):  # same order everywhere (D-188)
        lock_person(person)


def merge(actor, source, target):
    """Move every entry of `source` to `target` (see the module). Raises ValidationError when
    merge_problem says no. Returns the MergePlan of what moved."""
    with transaction.atomic():
        source, target = _lock(Project, source, target)
        if problem := merge_problem(source, target):
            raise ValidationError(problem)
        _lock_people(plan(source, target).people)
        done = plan(source, target)  # nobody can change these weeks any more
        moved = list(TimeEntry.objects.filter(project=source).values_list("pk", flat=True))
        before = {"code": source.code, "active": source.active}
        source_id = audit_id(source)
        if done.tasks_added:
            old_tasks = sorted(audit_id(t) for t in target.tasks.all())
            target.tasks.add(*done.tasks_added)
            record(
                AuditLog.Action.UPDATE,
                "Project",
                audit_id(target),
                actor=actor,
                before={"tasks": old_tasks},
                after={
                    "tasks": sorted(audit_id(t) for t in target.tasks.all()),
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
                "tasks_added": [audit_id(t) for t in done.tasks_added],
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


# --- tasks (Change 21, D-225) --------------------------------------------------------------


@dataclass
class TaskMergePlan:
    """What a task merge moves (the preview) or moved."""

    source: Task
    target: Task
    entries: int = 0
    minutes: int = 0
    people: list = field(default_factory=list)  # [Employee] by code
    weeks: list = field(default_factory=list)  # [date] Sundays
    projects_added: list = field(default_factory=list)  # [Project] that will also allow target


def task_merge_problem(source, target):
    """Why task `source` can't be merged into task `target`, or ""."""
    if target is None:
        return "Choose the task to merge into."
    if source.pk == target.pk:
        return "A task can't be merged into itself."
    if source.merged_into_id:
        return f'"{source.name}" was already merged into another task.'
    if target.merged_into_id:
        return f'"{target.name}" was merged into another task: choose that one.'
    if not target.active:
        return f'"{target.name}" is closed. Make it active first, or choose another task.'
    return ""


def task_plan(source, target):
    """The preview: what merging task `source` into task `target` would move and allow."""
    entries = TimeEntry.objects.filter(task=source)
    rows = list(entries.values_list("timesheet__employee", "timesheet__week_start", "minutes"))
    allowing = set(Project.objects.filter(tasks=source).values_list("pk", flat=True))
    allowing |= set(entries.exclude(project__isnull=True).values_list("project", flat=True))
    already = set(Project.objects.filter(tasks=target).values_list("pk", flat=True))
    return TaskMergePlan(
        source=source,
        target=target,
        entries=len(rows),
        minutes=sum(minutes for _, _, minutes in rows),
        people=list(
            Employee.objects.filter(pk__in={r[0] for r in rows}).order_by("employee_code", "pk")
        ),  # fmt: skip
        weeks=sorted({week for _, week, _ in rows}),
        projects_added=sorted(
            Project.objects.filter(pk__in=allowing - already), key=lambda p: p.sort_key
        ),
    )


def merge_task(actor, source, target):
    """Move every entry of task `source` to task `target` (see the module). Raises
    ValidationError when task_merge_problem says no. Returns the TaskMergePlan of what moved."""
    with transaction.atomic():
        source, target = _lock(Task, source, target)
        if problem := task_merge_problem(source, target):
            raise ValidationError(problem)
        _lock_people(task_plan(source, target).people)
        done = task_plan(source, target)  # nobody can change these weeks any more
        moved = list(TimeEntry.objects.filter(task=source).values_list("pk", flat=True))
        before = {"code": source.code, "active": source.active}
        source_id = audit_id(source)
        for project in done.projects_added:
            project.tasks.add(target)
        if done.projects_added:
            record(
                AuditLog.Action.UPDATE,
                "Task",
                audit_id(target),
                actor=actor,
                after={
                    "allowed_on": [audit_id(p) for p in done.projects_added],
                    "merged_from": source_id,
                },
            )
        TimeEntry.objects.filter(pk__in=moved).update(task=target)  # the task only
        left = sorted(audit_id(p) for p in source.projects.all())
        source.projects.clear()  # it leaves every project's list; the target is there
        source.code, source.active, source.merged_into = None, False, target
        source.save(update_fields=["code", "active", "merged_into"])
        record(
            AuditLog.Action.UPDATE,
            "Task",
            source_id,
            actor=actor,
            before={**before, "projects": left},
            after={
                "merged_into": audit_id(target),
                "into_name": target.name,
                "code": None,
                "code_freed": before["code"],
                "active": False,
                "projects": [],
                "entries": moved,
                "minutes": done.minutes,
                "people": [p.employee_code for p in done.people],
                "weeks": [w.isoformat() for w in done.weeks],
                "projects_now_allowing_target": [audit_id(p) for p in done.projects_added],
            },
        )
    return done
