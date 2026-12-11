"""Projects with their budgets and allowed tasks from a file (Change 16, D-203).

The app gives every new project its I-code (D-155); a file never sets one. A line finds an
existing project by its code, or by its name when it has no code — so the same file can be
imported again without adding anything twice. Saving goes through project_admin.py, like the
Admin pages, with the same audit rows.
"""

import re
from dataclasses import dataclass, field

from django.db import transaction

from apps.compensation.services.pay import MAX_MONEY, money
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns
from apps.projects.models import Project, Task
from apps.projects.services.project_admin import save_project, set_project_tasks

REQUIRED = {
    "name": "The project's name. Without a code, a project with this name is updated and a new "
    "name is added.",
}
OPTIONAL = {
    "code": "The app's own code (I-001) of a project that exists, e.g. to rename it. Leave it "
    "empty for a new project: the app gives it the next code.",
    "active": "true or false; empty = true.",
    "budget": "In USD, like 25000 or 25,000.00; empty = no budget.",
    "costs_from": "Costs count from this date, like 2026-01-01; empty = all time.",
    "allowed_tasks": "Task codes like DEV;TST. Empty = every active task for a new project, "
    "unchanged for one that exists.",
}


@dataclass
class ProjectResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    changes: list = field(default_factory=list)  # [(code, "created"|"updated", {f: (old, new)})]


def _snapshot(project):
    return {
        "name": project.name,
        "active": project.active,
        "budget": project.budget,
        "costs_from": project.costs_from,
        "allowed_tasks": ", ".join(sorted(t.code for t in project.tasks.all())),
    }


def _amount(cells):
    try:
        amount = money(cells.text("budget"))
    except ValueError:
        amount = -1
    if amount is not None and not 0 <= amount <= MAX_MONEY:
        cells.refuse("budget is not an amount like 25000.00.")
        return None
    return amount


def _tasks(cells, project, tasks):
    """The Task objects of the cell; None when it is empty."""
    codes = [c for c in re.split(r"[;,\s]+", cells.text("allowed_tasks").upper()) if c]
    if not codes:
        return None
    allowed = {t.pk for t in project.tasks.all()} if project else set()
    found = []
    for code in dict.fromkeys(codes):
        task = tasks.get(code)
        if task is None:
            cells.refuse(f"task {code} does not exist.")
        elif not task.active and task.pk not in allowed:
            cells.refuse(f"task {code} is no longer active.")
        else:
            found.append(task)
    return found


def import_projects(rows, *, columns, actor, dry_run=False):
    """Add and update projects, all or nothing. `dry_run` does it all and rolls back."""
    if errors := missing_columns(REQUIRED, columns):
        raise ImportRefused(errors)
    existing = list(Project.objects.prefetch_related("tasks"))
    by_code = {p.code: p for p in existing}
    by_name = {}
    for project in existing:
        by_name.setdefault(project.name.casefold(), []).append(project)
    tasks = {t.code: t for t in Task.objects.all()}
    errors, parsed, seen = [], [], {}
    for index, raw in enumerate(rows):
        cells = Cells(raw, index, errors)
        name, code = cells.required("name"), cells.text("code").upper()
        cells.limit("name", name, Project, "name")
        same_name = by_name.get(name.casefold(), [])
        project = None
        if code:
            project = by_code.get(code)
            if project is None:
                cells.refuse(
                    f"there is no project {code}. Leave code empty for a new project: the app "
                    "gives it the next one."
                )
            elif any(p.pk != project.pk for p in same_name):
                cells.refuse(f'the name "{name}" already belongs to {same_name[0].code}.')
        elif len(same_name) > 1:
            codes = " and ".join(p.code for p in same_name)
            cells.refuse(f'{codes} are both called "{name}": add the code column to say which.')
        elif same_name:
            project = same_name[0]
        for key in {name.casefold(), project.code if project else ""} - {""}:
            if seen.get(key, cells.line) != cells.line:
                cells.refuse(f'project "{name}" repeats line {seen[key]}.')
                break
            seen[key] = cells.line
        values = {"name": name}
        if "active" in columns:
            values["active"] = cells.flag("active", default=True)
        if "budget" in columns:
            values["budget"] = _amount(cells)
        if "costs_from" in columns:
            values["costs_from"] = cells.date("costs_from")
        parsed.append((project, values, _tasks(cells, project, tasks)))
    if errors:
        raise ImportRefused(errors)
    result = ProjectResult()
    with transaction.atomic():
        for project, values, chosen in parsed:
            before = _snapshot(project) if project else None
            project = project or Project()
            for name, value in values.items():
                setattr(project, name, value)
            save_project(actor, project)
            if before is None and chosen is None:
                chosen = [t for t in tasks.values() if t.active]  # as the Admin offers (D-149)
            if chosen is not None:
                set_project_tasks(actor, project, chosen)
            after = _snapshot(Project.objects.prefetch_related("tasks").get(pk=project.pk))
            if before is None:
                result.created += 1
                result.changes.append((f"{project.code} {project.name}", "created", {}))
                continue
            changed = {f: (before[f], after[f]) for f in after if after[f] != before[f]}
            if changed:
                result.updated += 1
                result.changes.append((project.code, "updated", changed))
            else:
                result.unchanged += 1
        if dry_run:
            transaction.set_rollback(True)
    return result
