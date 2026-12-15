"""Projects with their budgets and allowed tasks from a file (Change 16, D-203; Change 20,
D-221; Change 21, D-227).

The code column holds the company's own code, taken as given (codes.py: capitals and spaces
don't matter; a new code must fit PROJECT_CODE_FORMAT). A line finds an existing project by its
code, or by its name when it has no code — so the same file can be imported again without
adding anything twice. A new code adds the project with it, or gives it to the one project of
that name still without a code (Code pending, D-220); a new name without a code adds a project
with Code pending. Saving goes through project_admin.py, like the Admin pages, with the same
audit rows.

allowed_tasks holds the company's task codes (capitals and spaces don't matter). A task still
without a code (Code pending, D-226) can't be named in a file, so it stays allowed on a project
whose list the file sets. A new project without the column starts with the standard tasks
(D-223).
"""

import re
from dataclasses import dataclass, field

from django.db import transaction

from apps.compensation.services.pay import MAX_MONEY, money
from apps.directory.services.uploads import Cells, ImportRefused, missing_columns
from apps.projects.models import Project, Task
from apps.projects.services.codes import format_problem, normalize
from apps.projects.services.project_admin import save_project, set_project_tasks
from apps.projects.services.tasks import standard_tasks

REQUIRED = {
    "name": "The project's name. Without a code, a project with this name is updated and a new "
    'name is added with "Code pending".',
}
OPTIONAL = {
    "code": "The company's code, like I-4711 (capitals and spaces don't matter). A project with "
    "this code is updated; a new code adds the project with it, or gives it to the project of "
    'this name that is still "Code pending".',
    "active": "true or false; empty = true.",
    "budget": "In USD, like 25000 or 25,000.00; empty = no budget.",
    "costs_from": "Costs count from this date, like 2026-01-01; empty = all time.",
    "allowed_tasks": "Task codes like DEV;TST (capitals don't matter). Empty = the standard tasks "
    'for a new project, unchanged for one that exists. Tasks still "Code pending" stay allowed.',
}


@dataclass
class ProjectResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    changes: list = field(default_factory=list)  # [(code, "created"|"updated", {f: (old, new)})]


def _snapshot(project):
    return {
        "code": project.code_label,
        "name": project.name,
        "active": project.active,
        "budget": project.budget,
        "costs_from": project.costs_from,
        "allowed_tasks": ", ".join(sorted(t.reference for t in project.tasks.all())),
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
    codes = [normalize(c) for c in re.split(r"[;,\s]+", cells.text("allowed_tasks")) if c]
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


def _pending_of_that_name(cells, name, same_name):
    """For a new code: the one project of this name still without a code, which gets it; None
    adds a new project. Refused when the name belongs to a project with another code."""
    if coded := [p for p in same_name if p.code]:
        cells.refuse(f'the name "{name}" already belongs to {coded[0].reference}.')
        return None
    if len(same_name) > 1:
        cells.refuse(
            f'{len(same_name)} projects called "{name}" have no code yet: set it in Admin → '
            "Projects to review."
        )
        return None
    return same_name[0] if same_name else None


def import_projects(rows, *, columns, actor, dry_run=False):
    """Add and update projects, all or nothing. `dry_run` does it all and rolls back."""
    if errors := missing_columns(REQUIRED, columns):
        raise ImportRefused(errors)
    existing = list(Project.objects.filter(merged_into__isnull=True).prefetch_related("tasks"))
    by_code = {p.code: p for p in existing if p.code}
    by_name = {}
    for project in existing:
        by_name.setdefault(project.name.casefold(), []).append(project)
    tasks = {t.code: t for t in Task.objects.filter(code__isnull=False)}
    errors, parsed, seen = [], [], {}
    for index, raw in enumerate(rows):
        cells = Cells(raw, index, errors)
        name, code = cells.required("name"), normalize(cells.text("code"))
        cells.limit("name", name, Project, "name")
        same_name = by_name.get(name.casefold(), [])
        project, new_code = None, None
        if code:
            project = by_code.get(code)
            if project is None:
                new_code = code
                if problem := format_problem(code):
                    cells.refuse(problem[0].lower() + problem[1:])
                project = _pending_of_that_name(cells, name, same_name)
            elif other := next((p for p in same_name if p.pk != project.pk), None):
                cells.refuse(f'the name "{name}" already belongs to {other.reference}.')
        elif len(same_name) > 1:
            names = " and ".join(p.reference for p in same_name)
            cells.refuse(f'{names} are both called "{name}": add the code column to say which.')
        elif same_name:
            project = same_name[0]
        for key in {name.casefold(), code} - {""}:
            if seen.get(key, cells.line) != cells.line:
                cells.refuse(f'project "{name}" repeats line {seen[key]}.')
                break
            seen[key] = cells.line
        values = {"name": name, "code": new_code} if new_code else {"name": name}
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
                chosen = list(standard_tasks())  # as the Admin offers (D-149, D-223)
            elif chosen is not None:  # a file can't name a Code pending task: it stays (D-227)
                chosen += [t for t in project.tasks.all() if t.code is None]
            if chosen is not None:
                set_project_tasks(actor, project, chosen)
            after = _snapshot(Project.objects.prefetch_related("tasks").get(pk=project.pk))
            if before is None:
                result.created += 1
                result.changes.append((str(project), "created", {}))
                continue
            changed = {f: (before[f], after[f]) for f in after if after[f] != before[f]}
            if changed:
                result.updated += 1
                result.changes.append((str(project), "updated", changed))
            else:
                result.unchanged += 1
        if dry_run:
            transaction.set_rollback(True)
    return result
