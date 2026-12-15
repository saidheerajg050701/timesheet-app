"""Tasks and charge codes (Change 10, D-148–D-151): the one place for what a task means.

A charge code is "<project code>-<task code>", e.g. I-4711-DEV. It is worked out, never
stored. Project work saved before tasks existed has no task: "Task not recorded". A project or
a task without the company's code makes the charge code "Code pending" — never a made-up one
(D-220, D-226). Tasks are known by their id, never by their code (D-226).
"""

from django.db.models import Max

from apps.projects.models import CODE_PENDING
from apps.timesheets.models import Project, Task

TASK_NOT_RECORDED = "Task not recorded"


def charge_code(project, task):
    """ "I-4711-DEV"; just the project code when the entry has no task (history); "Code
    pending" while the project or the task has no code (D-220, D-226)."""
    if not project.code or (task is not None and not task.code):
        return CODE_PENDING
    return f"{project.code}-{task.code}" if task is not None else project.code


def row_name(project, task):
    """How a message names a project-work row: its charge code ("I-4711-DEV") when it has one;
    otherwise the project's and the task's names, so two Code pending rows are never confused:
    "Office move (Code pending) · DEV", "I-4711 · Data migration (Code pending)" (D-226)."""
    code = charge_code(project, task)
    if code != CODE_PENDING:
        return code
    return f"{project.reference} · {task.reference}" if task is not None else project.reference


def task_label(task):
    """ "DEV Development", "Data migration (Code pending)", or "Task not recorded"."""
    return str(task) if task is not None else TASK_NOT_RECORDED


def task_problem(project, task):
    """Why project work on `project` can't be booked to `task`, or "" (D-151)."""
    if task is None:
        return f"project work needs a task — choose one for {project.reference}."
    if not task.active:
        return f"task {task.reference} is no longer active."
    if not project.tasks.filter(pk=task.pk).exists():
        return f"task {task.reference} is not allowed for project {project.reference}."
    return ""


def allowed_tasks(project):
    """The active tasks `project` allows, in list order (Task.BY_ORDER)."""
    return [t for t in project.tasks.all() if t.active]  # Task.Meta: by order


def task_choices(projects=None):
    """{project id: [[task id, "DEV Development"], …]} for every active project (or these) —
    what the grid's "+ Add row" and ⋮ dialogs know once a project is chosen (D-152, D-226)."""
    if projects is None:
        projects = Project.objects.filter(active=True)
    choices = {}
    for project in projects.prefetch_related("tasks"):
        choices[str(project.pk)] = [[str(t.pk), task_label(t)] for t in allowed_tasks(project)]
    return choices


def active_tasks():
    return Task.objects.filter(active=True)


SORT_STEP = 10  # a task added goes to the end of the lists
SORT_MAX = 32767  # PositiveSmallIntegerField


def next_sort_order():
    """The sort order that puts a new task last (from a week grid, D-224; from a file, D-230)."""
    last = Task.objects.aggregate(last=Max("sort_order"))["last"] or 0
    return min(last + SORT_STEP, SORT_MAX)


def standard_tasks():
    """The standard task list: every new project starts with these (D-149, D-223)."""
    return Task.objects.filter(active=True, standard=True)


def _current(tasks):
    """{pk: the task an entry naming it is saved to} — a merged task's entries go to the task
    it was merged into (and on, if that was merged too) (D-225)."""
    current = {}
    for pk, task in tasks.items():
        seen = {pk}
        while task.merged_into_id and task.merged_into_id not in seen:
            seen.add(task.merged_into_id)
            task = tasks[task.merged_into_id]
        current[pk] = task
    return current


def task_reader():
    """read(value) → the Task a posted task is saved to, or None. The value is the task's id
    (D-226) or — from a page drawn before Change 21 — its code; a merged task gives the task it
    was merged into, so a week still open in a browser saves to it (D-225)."""
    tasks = {t.pk: t for t in Task.objects.all()}
    current = _current(tasks)
    by_id = {str(pk): task for pk, task in current.items()}
    by_code = {tasks[pk].code: task for pk, task in current.items() if tasks[pk].code}

    def read(value):
        value = (value or "").strip()
        if not value:
            return None
        return by_id.get(value) if value.isdigit() else by_code.get(value.upper())

    return read
