"""A missing task added from a week grid (Change 21, D-224): the one place for its rules.

While entering a timesheet, a person who can't find a task on the chosen project adds it — with
the company's code when they know it ("Add task with code X"), or as "Other – task not in the
list" (Code pending, D-226) — or uses an existing task that the project doesn't allow yet ("Use
SEC Security on this project", the owner's choice). Before adding, tasks with the same code or a
similar name are shown so they can pick one instead (adding.similar, shared with projects).

A new task is active at once and allowed on THAT project only, so colleagues booking that project
see it; it is not on the standard list (D-223) until HR makes it available on all projects
(review.py). Using an existing task allows it on the project at once. Both are audited, HR admins
are emailed (NOTIFY_HR_OF_NEW_TASKS), and new tasks may be limited per person per day
(TASK_ADDS_PER_DAY, 0 = no limit). HR reviews them in Admin → Tasks to review.
"""

from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.projects.models import Project, Task
from apps.projects.services import adding
from apps.projects.services.codes import TASKS, audit_id, normalize
from apps.projects.services.tasks import allowed_tasks

NAME_LENGTH = Task._meta.get_field("name").max_length  # 80
SORT_STEP = 10  # a task added goes to the end of the lists
SORT_MAX = 32767  # PositiveSmallIntegerField


@dataclass
class TaskChoices:
    """What the task box offers below the project's matching tasks (D-224)."""

    use: Task | None = None  # "Use <task> on this project": the typed code is a task it lacks
    code: str = ""  # "Add task with code X": the typed text is a free, valid code
    limit_note: str = ""  # the daily limit is reached: no new task today


@dataclass
class Added:
    """The answer to an add: the task now picked, or what to pick instead."""

    task: Task | None = None
    used: bool = False  # an existing task, now allowed on the project
    same_code: Task | None = None  # this code is taken: use that task, never add
    similar: list = field(default_factory=list)  # similar names: use one, or add anyway
    allowed_here: set = field(default_factory=set)  # ids of the tasks the project allows


def project_problem(project):
    """Why tasks can't be added to `project` from a week grid, or ""."""
    if project is None or not project.active or project.merged_into_id:
        return "Choose an active project first."
    return ""


def usable(task):
    """Active and not merged: a task that may be picked or allowed on a project."""
    return task is not None and task.active and task.merged_into_id is None


# --- the list ------------------------------------------------------------------------------


def tasks_for(project, text):
    """The active tasks `project` allows whose code or name contains `text` (any case, the code
    also without spaces), all of them for an empty text — in list order (Task.BY_ORDER)."""
    text = (text or "").strip()
    code, words = normalize(text), text.casefold()
    return [
        t
        for t in allowed_tasks(project)
        if not text or (t.code and code in t.code) or words in t.name.casefold()
    ]


def limit_problem(employee, now):
    """Why `employee` can't add another task today, or "" (no limit when 0 or empty)."""
    return adding.limit_problem(Task, employee, now, settings.TASK_ADDS_PER_DAY, "task")


def task_choices_for(text, project, employee, now):
    """What the task box offers after the matches (D-224). "Other – task not in the list" is
    always offered (the template), unless the limit is reached; "Use X on this project" even
    then (it adds nothing new)."""
    choices = TaskChoices()
    code = normalize(text)
    taken = TASKS.owner(code) if code else None
    if usable(taken) and not project.tasks.filter(pk=taken.pk).exists():
        choices.use = taken
    if note := limit_problem(employee, now):
        choices.limit_note = note
    elif TASKS.looks_like_a_code(text):
        choices.code = code
    return choices


def similar_tasks(name):
    """Active tasks whose name is like `name`, most alike first (adding.similar)."""
    tasks = Task.objects.filter(active=True, merged_into__isnull=True)
    return adding.similar(tasks, name, lambda t: t.sort_key)


# --- adding and using ----------------------------------------------------------------------


def _allowed_ids(project):
    return set(project.tasks.values_list("pk", flat=True))


def _notify(row):
    if settings.NOTIFY_HR_OF_NEW_TASKS:
        from apps.notifications.services import events  # builds on this app (D-175)

        events.task_added(row)


def add_task(employee, project, *, code="", name="", description="", confirmed=False,
             where="own", now=None):  # fmt: skip
    """Add a task on `project` for `employee` from a week grid (D-224). Returns Added: the new
    task; or the task that already has this code (never added twice); or, unless `confirmed`,
    the tasks with a similar name to pick from. Raises ValidationError with the problems."""
    now = now or timezone.now()
    if problem := project_problem(project):
        raise ValidationError(problem)
    code, name, description = adding.clean(TASKS, code, name, description, name_length=NAME_LENGTH)
    if code and (taken := TASKS.owner(code)):
        return Added(same_code=taken, allowed_here=_allowed_ids(project))
    if not confirmed and (similar := similar_tasks(name)):
        return Added(similar=similar, allowed_here=_allowed_ids(project))
    try:
        with transaction.atomic():
            adding.lock_adder(employee)
            if problem := limit_problem(employee, now):  # counted under the lock
                raise ValidationError(problem)
            last = Task.objects.aggregate(last=Max("sort_order"))["last"] or 0
            task = Task.objects.create(
                code=code,
                name=name,
                description=description,
                sort_order=min(last + SORT_STEP, SORT_MAX),
                standard=False,  # on this project only, until HR decides (D-223, D-225)
                added_by=employee,
                added_at=now,
                added_on=project,
            )
            project.tasks.add(task)
            row = record(
                AuditLog.Action.CREATE,
                "Task",
                audit_id(task),
                actor=employee,
                after={
                    "id": task.pk,
                    "code": task.code,
                    "name": task.name,
                    "description": task.description,
                    "project": audit_id(project),
                    "project_id": project.pk,
                    "added_by": employee.employee_code,
                    "where": adding.where_label(where),
                },
            )
            _notify(row)
    except IntegrityError:  # someone saved the same code a moment earlier
        return Added(same_code=TASKS.owner(code), allowed_here=_allowed_ids(project))
    return Added(task=task)


def use_task(employee, project, task, *, where="own"):
    """Allow the existing `task` on `project` at once, so `employee` can book it (the owner's
    choice for a task the project doesn't allow yet, D-224): audited on the project, HR is
    emailed. A task the project already allows is just picked. Raises ValidationError."""
    if problem := project_problem(project):
        raise ValidationError(problem)
    if not usable(task):
        raise ValidationError("That task is closed: ask HR to open it again.")
    with transaction.atomic():
        project = Project.objects.select_for_update().get(pk=project.pk)
        if project.tasks.filter(pk=task.pk).exists():
            return Added(task=task)
        before = sorted(audit_id(t) for t in project.tasks.all())
        project.tasks.add(task)
        row = record(
            AuditLog.Action.UPDATE,
            "Project",
            audit_id(project),
            actor=employee,
            before={"tasks": before},
            after={
                "tasks": sorted(audit_id(t) for t in project.tasks.all()),
                "task_allowed": audit_id(task),
                "task_id": task.pk,
                "project_id": project.pk,
                "added_by": employee.employee_code,
                "where": adding.where_label(where),
            },
        )
        _notify(row)
    return Added(task=task, used=True)
