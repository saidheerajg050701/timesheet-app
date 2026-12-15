"""A missing project added from a week grid (Change 20, D-218): the one place for its rules.

While entering a timesheet, a person who can't find a project adds it — with the company's
code when they know it ("Add project with code X"), or as "Other – project not in the list"
(Code pending, D-220). Before adding, projects with the same code or a similar name are shown
so they can pick one instead. The new project is active at once, visible to everyone in search,
allows the standard task list (D-149, D-223: the tasks Admin → Add project ticks) and has no
budget. It is audited, may be limited per person per day (PROJECT_ADDS_PER_DAY, 0 = no limit)
and HR admins are emailed (NOTIFY_HR_OF_NEW_PROJECTS). HR reviews it (review.py). What adding
a project and adding a task share is in adding.py.
"""

from dataclasses import dataclass, field

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.projects.models import Project
from apps.projects.services import adding
from apps.projects.services.codes import PROJECTS, audit_id, looks_like_a_code, normalize, owner
from apps.projects.services.tasks import standard_tasks

NAME_LENGTH = Project._meta.get_field("name").max_length  # 120
WHERE = adding.WHERE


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


def added_today(employee, now):
    """How many projects `employee` added on today's date in the company's time zone."""
    return adding.added_today(Project, employee, now)


def limit_problem(employee, now):
    """Why `employee` can't add another project today, or "" (no limit when 0 or empty)."""
    return adding.limit_problem(Project, employee, now, settings.PROJECT_ADDS_PER_DAY, "project")


def add_choices(text, employee, now):
    """What the grid's search box offers after the matches (D-218). "Other – project not in
    the list" is always offered (the template), unless the limit is reached."""
    if note := limit_problem(employee, now):
        return AddChoices(limit_note=note)
    return AddChoices(code=normalize(text) if looks_like_a_code(text) else "")


def similar_projects(name):
    """Active projects whose name is like `name`, most alike first (adding.similar)."""
    projects = Project.objects.filter(active=True, merged_into__isnull=True)
    return adding.similar(projects, name, lambda p: p.sort_key)


def add_project(employee, *, code="", name="", description="", confirmed=False, where="own",
                now=None):  # fmt: skip
    """Add a project for `employee` from a week grid (D-218). Returns Added: the new project;
    or the project that already has this code (never added twice); or, unless `confirmed`,
    the projects with a similar name to pick from. Raises ValidationError with the problems."""
    now = now or timezone.now()
    code, name, description = adding.clean(
        PROJECTS, code, name, description, name_length=NAME_LENGTH
    )
    if code and (taken := owner(code)):
        return Added(same_code=taken)
    if not confirmed and (similar := similar_projects(name)):
        return Added(similar=similar)
    try:
        with transaction.atomic():
            adding.lock_adder(employee)
            if problem := limit_problem(employee, now):  # counted under the lock
                raise ValidationError(problem)
            project = Project.objects.create(
                code=code,
                name=name,
                description=description,
                added_by=employee,
                added_at=now,
            )
            project.tasks.set(standard_tasks())  # the standard task list (D-149, D-223)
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
                    "where": adding.where_label(where),
                    "tasks": sorted(audit_id(t) for t in project.tasks.all()),
                },
            )
            if settings.NOTIFY_HR_OF_NEW_PROJECTS:
                from apps.notifications.services import events  # builds on this app (D-175)

                events.project_added(row)
    except IntegrityError:  # someone saved the same code a moment earlier
        return Added(same_code=owner(code))
    return Added(project=project)
