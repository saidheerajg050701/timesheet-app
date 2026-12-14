"""The command palette's search (Change 15, D-185): pages, the person's own weeks, projects
and — for people who may open them — people.

It finds, it never grants: every result is a link to a page that exists already and that the
viewer may open today, and that page still checks access itself. Who sees what comes only
from permissions.py (menu_for, team_scope, can_access_payroll); names and Employee IDs are
the only things shown about a person — never pay.
"""

from dataclasses import dataclass
from urllib.parse import urlencode

from django.db.models import Q
from django.urls import reverse

from apps.directory.models import Employee
from apps.directory.services.navigation import sidebar
from apps.directory.services.permissions import can_access_payroll, menu_for, team_scope

LIMIT = 6  # results per group
MIN_TEXT = 2  # letters before projects and people are searched


@dataclass
class Result:
    label: str
    detail: str
    url: str
    icon: str
    outside: bool = False  # not an app page (the Django Admin): loads the ordinary way


def _words(text):
    return [word for word in (text or "").lower().split() if word]


def _matches(words, *texts):
    haystack = " ".join(texts).lower()
    return all(word in haystack for word in words)


def pages(viewer, words):
    """The sidebar's items for this person — exactly what they may open — and Profile."""
    found = []
    for group in sidebar(menu_for(viewer))["groups"]:
        for item in group["items"]:
            if _matches(words, item["label"], group["label"]):
                found.append(
                    Result(
                        item["label"], group["label"], item["url"], item["icon"], item["outside"]
                    )
                )
    if _matches(words, "Profile", "password", viewer.first_name, viewer.last_name):
        found.append(Result("Profile", "Your details and password", reverse("profile"), "user"))
    return found


def weeks(viewer, words, now):
    """The person's own recent weeks (the list on My timesheets), e.g. "oct 18", "draft"."""
    from apps.timesheets.services.weeks import STATUS_LABELS, my_weeks

    found = []
    for state, *_ in my_weeks(viewer, now):
        label = f"Week of {state.week_start:%b %-d, %Y}"
        status = STATUS_LABELS[state.status]
        if _matches(words, label, status, "timesheet"):
            url = reverse("timesheet_week", args=[state.week_start])
            found.append(Result(label, status, url, "calendar-days"))
    return found[:LIMIT]


def projects(text):
    """Projects by code or name (projects.search_projects): their Project hours report,
    which everyone may open and which shows each person only the hours they may see."""
    from apps.projects.services.projects import search_projects

    report = reverse("project_hours")
    return [
        Result(
            str(project),  # "I-4711 Name", or "Name (Code pending)" (D-220)
            "Project hours",
            f"{report}?{urlencode({'project': project.pk})}",
            "chart-column",
        )
        for project in search_projects(text)[:LIMIT]
    ]


def people(viewer, words, now):
    """People the viewer may open a page about: a manager's reporting tree and an admin's
    everyone → their Team page (permissions.team_scope); payroll → the latest finished pay
    period's register with its Employee filter set, which payroll can open for anyone.
    Everyone else finds no people."""
    team = team_scope(viewer) if menu_for(viewer)["team"] else set()
    payroll = can_access_payroll(viewer)
    if not team and not payroll:
        return []
    query = Employee.objects.all() if payroll else Employee.objects.filter(pk__in=team)
    for word in words:
        query = query.filter(
            Q(first_name__icontains=word)
            | Q(last_name__icontains=word)
            | Q(employee_code__icontains=word)
        )
    register = _latest_register(now) if payroll else ""
    found = []
    for person in query.exclude(pk=viewer.pk).order_by("first_name", "last_name", "pk")[:LIMIT]:
        name = f"{person.first_name} {person.last_name}"
        if person.pk in team:
            url = reverse("team_member", args=[person.employee_code])
            found.append(Result(name, f"{person.employee_code} · Team", url, "users"))
        else:
            url = f"{register}?{urlencode({'employee': person.employee_code})}"
            found.append(Result(name, f"{person.employee_code} · Pay register", url, "banknote"))
    return found


def _latest_register(now):
    from apps.payroll.services.register import ended_periods

    return reverse("payroll_period", args=[ended_periods(now)[0]])


def search(viewer, text, now):
    """[(group, [Result])] for what was typed; with nothing typed, the pages."""
    words = _words(text)
    groups = [("Pages", pages(viewer, words))]
    if words:
        groups.append(("My weeks", weeks(viewer, words, now)))
    if len((text or "").strip()) >= MIN_TEXT:
        groups.append(("Projects", projects(text.strip())))
        groups.append(("People", people(viewer, words, now)))
    return [(label, results) for label, results in groups if results]
