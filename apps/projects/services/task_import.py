"""Tasks from a file (Change 22, D-230): the same rules as the projects file and Change 21.

The code column holds the company's own task code (codes.TASKS: capitals and spaces don't
matter; a new code must fit TASK_CODE_FORMAT). A line finds a task by its code, or by its name
when it has no code (file_lookup.Lookup, shared with the projects file), so the same file can be
imported again without adding anything twice. A new code adds the task with it, or gives it to
the one task of that name still without a code (Code pending, D-226); a new name without a code
adds a task with Code pending. `standard` says whether every new project starts with the task
(the Admin checkbox, D-223) — it doesn't add the task to existing projects: that stays HR's
"Make available on all projects". Saving goes through project_admin.save_task, like Admin → Tasks,
with the same audit rows.
"""

from dataclasses import dataclass, field

from django.db import transaction

from apps.directory.services.uploads import Cells, ImportRefused, missing_columns
from apps.projects.models import Task
from apps.projects.services.codes import TASKS
from apps.projects.services.file_lookup import Lookup
from apps.projects.services.project_admin import save_task
from apps.projects.services.tasks import next_sort_order

REQUIRED = {
    "name": "The task's name, up to 80 characters. Without a code, a task with this name is "
    'updated and a new name is added with "Code pending".',
}
OPTIONAL = {
    "code": "The company's code, like DEV (capitals and spaces don't matter). A task with this "
    "code is updated; a new code adds the task with it, or gives it to the task of this name "
    'that is still "Code pending".',
    "description": "Up to 500 characters; empty = none.",
    "standard": "true or false: every new project starts with the task. Empty = true for a new "
    "task, unchanged for one that exists.",
    "active": "true or false; empty = true for a new task, unchanged for one that exists.",
}
FLAGS = ("standard", "active")


@dataclass
class TaskResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    changes: list = field(default_factory=list)  # [(task, "created"|"updated", {f: (old, new)})]


def _snapshot(task):
    return {
        "code": task.code_label,
        "name": task.name,
        "description": task.description,
        "standard": task.standard,
        "active": task.active,
    }


def current_rows():
    """Every task except merged ones, in this file's columns: what Admin → Data uploads →
    Download current data gives (D-231). Uploaded again unchanged, it changes nothing."""
    tasks = sorted(Task.objects.filter(merged_into__isnull=True), key=lambda t: t.sort_key)
    return [
        {
            "name": task.name,
            "code": task.code or "",
            "description": task.description,
            "standard": task.standard,
            "active": task.active,
        }
        for task in tasks
    ]


def import_tasks(rows, *, columns, actor, dry_run=False):
    """Add and update tasks, all or nothing. `dry_run` does it all and rolls back."""
    if errors := missing_columns(REQUIRED, columns):
        raise ImportRefused(errors)
    lookup = Lookup(
        list(Task.objects.filter(merged_into__isnull=True)),
        TASKS,
        "Admin → Projects → Tasks → Tasks to review",
    )
    errors, parsed = [], []
    for index, raw in enumerate(rows):
        cells = Cells(raw, index, errors)
        name = cells.required("name")
        cells.limit("name", name, Task, "name")
        task, new_code = lookup.find(cells, name, cells.text("code"))
        values = {"name": name, "code": new_code} if new_code else {"name": name}
        if "description" in columns:
            values["description"] = cells.text("description")
            cells.limit("description", values["description"], Task, "description")
        for flag in FLAGS:
            if flag in columns and (cells.text(flag) or task is None):
                values[flag] = cells.flag(flag, default=True)
        parsed.append((task, values))
    if errors:
        raise ImportRefused(errors)
    result = TaskResult()
    with transaction.atomic():
        for task, values in parsed:
            before = _snapshot(task) if task else None
            task = task or Task(sort_order=next_sort_order())
            for name, value in values.items():
                setattr(task, name, value)
            save_task(actor, task)
            after = _snapshot(task)
            if before is None:
                result.created += 1
                result.changes.append((str(task), "created", {}))
                continue
            changed = {f: (before[f], after[f]) for f in after if after[f] != before[f]}
            if changed:
                result.updated += 1
                result.changes.append((str(task), "updated", changed))
            else:
                result.unchanged += 1
        if dry_run:
            transaction.set_rollback(True)
    return result
