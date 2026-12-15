"""HR's review of projects and tasks (Change 20, D-219; Change 21, D-225): Admin → Projects →
Projects to review, and Admin → Projects → Tasks → Tasks to review.

Listed: everything active that someone added from a week grid and HR hasn't marked reviewed,
and everything active still without the company's code (Code pending, D-220, D-226) — reviewed
or not, until HR sets the code. HR sets or corrects the code, renames or closes it on its own
Admin page (project_admin.save_project / save_task), marks it reviewed here, makes a task
available on all projects (it joins the standard task list, D-223), or merges it into another
(merge.py). Who may do this: permissions.can_review_projects.
"""

from dataclasses import dataclass, field

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.projects.models import Project, Task
from apps.projects.services.codes import audit_id
from apps.timesheets.models import TimeEntry


@dataclass
class ToReview:
    project: Project
    minutes: int  # hours logged on it that count (D-213), any status
    people: int


@dataclass
class TaskToReview:
    task: Task
    minutes: int  # hours logged on it that count (D-213), any status
    people: int
    projects: list = field(default_factory=list)  # the projects that allow it


def _waiting(model, order):
    return (
        model.objects.filter(active=True, merged_into__isnull=True)
        .filter(Q(added_by__isnull=False, reviewed_at__isnull=True) | Q(code__isnull=True))
        .select_related("added_by", "reviewed_by")
        .order_by(*order)
    )


def waiting():
    """The projects to review, sorted like every list (Project.BY_CODE)."""
    return _waiting(Project, Project.BY_CODE)


def tasks_waiting():
    """The tasks to review, sorted like every list (Task.BY_ORDER)."""
    return _waiting(Task, Task.BY_ORDER).select_related("added_on")


def logged(items, by="project"):
    """{project or task id: (counted minutes, people)} for these projects (or tasks)."""
    rows = (
        TimeEntry.objects.counted()
        .filter(**{f"{by}__in": items})
        .values(by)
        .annotate(minutes=Sum("minutes"), people=Count("timesheet__employee", distinct=True))
    )
    return {r[by]: (r["minutes"], r["people"]) for r in rows}


def projects_to_review():
    projects = list(waiting())
    hours = logged(projects)
    return [ToReview(p, *hours.get(p.pk, (0, 0))) for p in projects]


def tasks_to_review():
    tasks = list(tasks_waiting().prefetch_related("projects"))
    hours = logged(tasks, by="task")
    rows = []
    for task in tasks:
        projects = sorted(task.projects.all(), key=lambda p: p.sort_key)
        rows.append(TaskToReview(task, *hours.get(task.pk, (0, 0)), projects))
    return rows


def mark_reviewed(actor, item, *, now=None):
    """HR has looked at a project or a task (audited). One with Code pending stays listed until
    it has a code. Marking it twice changes nothing."""
    model = type(item)
    with transaction.atomic():
        item = model.objects.select_for_update().get(pk=item.pk)
        if item.reviewed_at is not None:
            return item
        item.reviewed_by, item.reviewed_at = actor, now or timezone.now()
        item.save(update_fields=["reviewed_by", "reviewed_at"])
        record(
            AuditLog.Action.UPDATE,
            model.__name__,
            audit_id(item),
            actor=actor,
            before={"reviewed": False},
            after={"reviewed": True},
        )
    return item


# --- make a task available on all projects (D-225) ---------------------------------------


def projects_without(task):
    """The active projects that don't allow `task` yet: what "Make available on all projects"
    adds it to."""
    return sorted(
        Project.objects.filter(active=True, merged_into__isnull=True).exclude(tasks=task),
        key=lambda p: p.sort_key,
    )


def everywhere_problem(task):
    if not task.active or task.merged_into_id:
        return f'"{task.name}" is closed or merged: open it again first.'
    return ""


def make_available_everywhere(actor, task):
    """Allow `task` on every active project and put it on the standard task list, so projects
    added later start with it too (the owner's choice, D-223). One audit row lists the projects.
    Returns the projects it was added to."""
    with transaction.atomic():
        task = Task.objects.select_for_update().get(pk=task.pk)
        if problem := everywhere_problem(task):
            raise ValidationError(problem)
        projects = projects_without(task)
        for project in projects:
            project.tasks.add(task)
        was_standard = task.standard
        task.standard = True
        task.save(update_fields=["standard"])
        if projects or not was_standard:
            record(
                AuditLog.Action.UPDATE,
                "Task",
                audit_id(task),
                actor=actor,
                before={"standard": was_standard},
                after={"standard": True, "projects_added": [audit_id(p) for p in projects]},
            )
    return projects
