"""HR's review of projects (Change 20, D-219): Admin → Projects → Projects to review.

Listed: every active project that someone added from a week grid and HR hasn't marked reviewed,
and every active project still without the company's code (Code pending, D-220) — reviewed or
not, until HR sets the code. HR sets or corrects the code, renames or closes it on the project's
own Admin page (project_admin.save_project), marks it reviewed here, or merges it into another
project (merge.py). Who may do this: permissions.can_review_projects.
"""

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.projects.models import Project
from apps.projects.services.codes import audit_id
from apps.timesheets.models import TimeEntry


@dataclass
class ToReview:
    project: Project
    minutes: int  # hours logged on it that count (D-213), any status
    people: int


def waiting():
    """The projects to review, sorted like every list (Project.BY_CODE)."""
    return (
        Project.objects.filter(active=True, merged_into__isnull=True)
        .filter(Q(added_by__isnull=False, reviewed_at__isnull=True) | Q(code__isnull=True))
        .select_related("added_by", "reviewed_by")
        .order_by(*Project.BY_CODE)
    )


def logged(projects):
    """{project id: (counted minutes, people)} for these projects."""
    rows = (
        TimeEntry.objects.counted()
        .filter(project__in=projects)
        .values("project")
        .annotate(minutes=Sum("minutes"), people=Count("timesheet__employee", distinct=True))
    )
    return {r["project"]: (r["minutes"], r["people"]) for r in rows}


def projects_to_review():
    projects = list(waiting())
    hours = logged(projects)
    return [ToReview(p, *hours.get(p.pk, (0, 0))) for p in projects]


def mark_reviewed(actor, project, *, now=None):
    """HR has looked at it (audited). A project with Code pending stays listed until it has a
    code. Marking it twice changes nothing."""
    with transaction.atomic():
        project = Project.objects.select_for_update().get(pk=project.pk)
        if project.reviewed_at is not None:
            return project
        project.reviewed_by, project.reviewed_at = actor, now or timezone.now()
        project.save(update_fields=["reviewed_by", "reviewed_at"])
        record(
            AuditLog.Action.UPDATE,
            "Project",
            audit_id(project),
            actor=actor,
            before={"reviewed": False},
            after={"reviewed": True},
        )
    return project
