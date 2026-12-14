"""Project search (Change 10b, D-157, D-158; Change 20, D-217): the one place for it.

Projects carry the company's own codes (apps/projects/services/codes.py); the app no longer
numbers them (D-155 is replaced by D-217). Lists are sorted by code as text, Code pending last
by name (Project.BY_CODE). A project merged into another (D-219) is never offered.
"""

from datetime import timedelta

from django.db.models import Q

from apps.projects.services.codes import normalize
from apps.timesheets.models import Project, TimeEntry

RECENT_WEEKS = 4  # "Your recent projects": the 4 weeks before the week being edited (D-158)


def search_projects(text, *, include_inactive=False):
    """Active projects whose code or name contains `text` — partial, any case, the code also
    without spaces ("i-47", "4711", "portal"); all active projects for an empty text. Sorted by
    code, Code pending last (D-157, D-217). Reports also offer inactive projects, which still
    have hours (D-161); a merged project has none and is never offered (D-219)."""
    text = (text or "").strip()
    projects = Project.objects.filter(merged_into__isnull=True)
    if not include_inactive:
        projects = projects.filter(active=True)
    if text:
        projects = projects.filter(Q(code__icontains=normalize(text)) | Q(name__icontains=text))
    return list(projects.order_by(*Project.BY_CODE))


def recent_projects(employee, week_start):
    """The active projects `employee` booked work to in the 4 weeks before `week_start`,
    sorted by code (D-158, D-217)."""
    entries = TimeEntry.objects.filter(
        timesheet__employee=employee,
        work_date__gte=week_start - timedelta(weeks=RECENT_WEEKS),
        work_date__lt=week_start,
        project__isnull=False,
    )
    ids = entries.values("project_id")
    return list(Project.objects.filter(active=True, pk__in=ids).order_by(*Project.BY_CODE))


def project_options(text, employee, week_start):
    """What the project search box lists (D-157, D-158): [(heading, [projects])].

    Empty box: "Your recent projects", then "All active projects" (the others). Typing:
    "Matching projects" — empty when nothing matches ("No matching project").
    """
    if (text or "").strip():
        groups = [("Matching projects", search_projects(text))]
    else:
        recent = recent_projects(employee, week_start)
        others = [p for p in search_projects("") if p not in recent]
        groups = [("Your recent projects", recent), ("All active projects", others)]
    return [(heading, projects) for heading, projects in groups if projects]
