"""A missing project added from a week grid (Change 20, D-218): the one place for its rules.

While entering a timesheet, a person who can't find a project adds it — with the company's
code when they know it ("Add project with code X"), or as "Other – project not in the list"
(Code pending, D-220). Before adding, projects with the same code or a similar name are shown
so they can pick one instead. The new project is active at once, visible to everyone in search,
allows the standard task list (every active task, as Admin → Add project ticks them) and has no
budget. It is audited, may be limited per person per day (PROJECT_ADDS_PER_DAY, 0 = no limit)
and HR admins are emailed (NOTIFY_HR_OF_NEW_PROJECTS). HR reviews it (review.py).
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from difflib import SequenceMatcher

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import Employee
from apps.projects.models import DESCRIPTION_LENGTH, Project
from apps.projects.services.codes import (
    audit_id,
    format_problem,
    looks_like_a_code,
    normalize,
    owner,
)
from apps.projects.services.tasks import active_tasks
from apps.timesheets.services.calendar import company_tz

NAME_LENGTH = Project._meta.get_field("name").max_length  # 120
SIMILAR_SHOWN = 5
SIMILAR_SPELLING = 0.8  # difflib ratio from which two names are "nearly the same"
WHERE = {  # the week grid it was added from (audit only)
    "own": "own week",
    "edit": "Edit directly",
    "approval": "Approvals edit",
}


@dataclass
class AddChoices:
    """What the search box offers below the matching projects."""

    code: str = ""  # "Add project with code X": the typed text is a free, valid code
    limit_note: str = ""  # the daily limit is reached: nothing can be added today


@dataclass
class Added:
    """The answer to an add: the new project, or what to pick instead."""

    project: Project | None = None
    same_code: Project | None = None  # this code is taken: use that project, never add
    similar: list = field(default_factory=list)  # similar names: use one, or add anyway


# --- the limit ---------------------------------------------------------------------------


def _day_bounds(now):
    day = timezone.localtime(now, company_tz()).date()
    start = datetime.combine(day, time.min, tzinfo=company_tz())
    return start, start + timedelta(days=1)


def added_today(employee, now):
    """How many projects `employee` added on today's date in the company's time zone."""
    start, end = _day_bounds(now)
    return Project.objects.filter(added_by=employee, added_at__gte=start, added_at__lt=end).count()


def limit_problem(employee, now):
    """Why `employee` can't add another project today, or "" (no limit when 0 or empty)."""
    limit = settings.PROJECT_ADDS_PER_DAY
    if limit and added_today(employee, now) >= limit:
        many = "project" if limit == 1 else "projects"
        return (
            f"You have added {limit} {many} today, the most allowed per day. Pick a project "
            "from the list, or ask HR to add it."
        )
    return ""


def add_choices(text, employee, now):
    """What the grid's search box offers after the matches (D-218). "Other – project not in
    the list" is always offered (the template), unless the limit is reached."""
    if note := limit_problem(employee, now):
        return AddChoices(limit_note=note)
    return AddChoices(code=normalize(text) if looks_like_a_code(text) else "")


# --- similar projects ----------------------------------------------------------------------


def _words(text):
    return re.findall(r"\w+", (text or "").casefold())


def _alike(typed, name):
    """Same words in any order, one name inside the other, or nearly the same spelling."""
    a, b = " ".join(typed), " ".join(name)
    if not a or not b:
        return 0.0
    if a == b or sorted(typed) == sorted(name):
        return 1.0
    if min(len(a), len(b)) >= 4 and (a in b or b in a):
        return 0.9
    ratio = SequenceMatcher(None, a, b).ratio()
    return ratio if ratio >= SIMILAR_SPELLING else 0.0


def similar_projects(name):
    """Active projects whose name is like `name`, most alike first (plain Python: a few
    hundred names at most; no database extras, D-188)."""
    typed = _words(name)
    found = []
    for project in Project.objects.filter(active=True, merged_into__isnull=True):
        if score := _alike(typed, _words(project.name)):
            found.append((-score, project.code is None, project.code or "", project.name, project))
    found.sort(key=lambda item: item[:4])
    return [item[-1] for item in found[:SIMILAR_SHOWN]]


# --- adding --------------------------------------------------------------------------------


def _clean(code, name, description):
    """(code or None, name, description) as they will be saved; ValidationError otherwise."""
    problems = []
    code = normalize(code)
    if code and (problem := format_problem(code)):
        problems.append(problem)
    name = " ".join((name or "").split())
    if not name:
        problems.append("Type the project's name.")
    elif len(name) > NAME_LENGTH:
        problems.append(f"The name is too long: at most {NAME_LENGTH} characters.")
    description = (description or "").strip()
    if len(description) > DESCRIPTION_LENGTH:
        problems.append(f"The description is too long: at most {DESCRIPTION_LENGTH} characters.")
    if problems:
        raise ValidationError(problems)
    return code or None, name, description


def add_project(employee, *, code="", name="", description="", confirmed=False, where="own",
                now=None):  # fmt: skip
    """Add a project for `employee` from a week grid (D-218). Returns Added: the new project;
    or the project that already has this code (never added twice); or, unless `confirmed`,
    the projects with a similar name to pick from. Raises ValidationError with the problems."""
    now = now or timezone.now()
    code, name, description = _clean(code, name, description)
    if code and (taken := owner(code)):
        return Added(same_code=taken)
    if not confirmed and (similar := similar_projects(name)):
        return Added(similar=similar)
    try:
        with transaction.atomic():
            Employee.objects.select_for_update(no_key=True).filter(pk=employee.pk).first()
            if problem := limit_problem(employee, now):  # counted under the lock
                raise ValidationError(problem)
            project = Project.objects.create(
                code=code,
                name=name,
                description=description,
                added_by=employee,
                added_at=now,
            )
            project.tasks.set(active_tasks())  # the standard task list (D-149, D-218)
            row = record(
                AuditLog.Action.CREATE,
                "Project",
                audit_id(project),
                actor=employee,
                after={
                    "id": project.pk,
                    "code": project.code,
                    "name": project.name,
                    "description": project.description,
                    "added_by": employee.employee_code,
                    "where": WHERE.get(where, WHERE["own"]),
                    "tasks": sorted(t.code for t in project.tasks.all()),
                },
            )
            if settings.NOTIFY_HR_OF_NEW_PROJECTS:
                from apps.notifications.services import events  # builds on this app (D-175)

                events.project_added(row)
    except IntegrityError:  # someone saved the same code a moment earlier
        return Added(same_code=owner(code))
    return Added(project=project)
