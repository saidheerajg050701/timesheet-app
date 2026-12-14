"""Projects carry the company's own codes (Change 20, D-217; was the app's I-001, I-002, …,
Change 10b) and the project search box (D-157, D-158): the grid's "+ Add row" and ⋮ Change row
search active projects, with the week owner's recent projects first while the box is empty."""

from datetime import date

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.projects.models import Project
from apps.projects.services.projects import project_options, recent_projects, search_projects
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services.calendar import week_start_for
from apps.timesheets.services.changes import raise_request
from tests.factories import (
    ProjectFactory,
    TimeEntryFactory,
    TimesheetFactory,
    owner_rights,
    task,
)

WEEK = date(2026, 10, 18)  # the current, open week at fixed_now
LAST_WEEK = date(2026, 10, 11)
PERIOD = date(2026, 9, 27)  # weeks of Sep 27 + Oct 4, both past their deadline
FORMAT = "starts with I, then letters, digits or dashes, at most 20 characters (e.g. I-4711)"


def url(model, view, *args):
    return reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_{view}", args=args)


def codes(projects):
    return [p.code for p in projects]


def test_codes_in_the_database(db):
    """T-238: the app numbers nothing any more: a project's code is the company's, unique, and
    stored in capitals without spaces (the database refuses another spelling, an empty code and a
    second project with the code); any number of projects may wait with Code pending. Lists are
    sorted by code as text, Code pending last by name — the same order in the database and in
    Python (D-217, D-220)."""
    ProjectFactory(code="I-4711", name="Customer Portal")
    for code in ("I-4711", "i-4712", "I 4712", ""):
        with pytest.raises(IntegrityError), transaction.atomic():
            Project.objects.create(name="Copy", code=code)
    ProjectFactory(code=None, name="Zeta")
    ProjectFactory(code=None, name="Alpha")
    for code in ("I-999", "IX-1", "I-1000"):
        ProjectFactory(code=code)
    listing = list(Project.objects.all())
    assert [p.code_label for p in listing] == [
        "I-1000", "I-4711", "I-999", "IX-1", "Code pending", "Code pending"
    ]  # fmt: skip
    assert [str(p) for p in listing[-2:]] == ["Alpha (Code pending)", "Zeta (Code pending)"]
    assert sorted(listing, key=lambda p: p.sort_key) == listing
    assert listing[1].reference == "I-4711" and listing[-1].reference == "Zeta (Code pending)"
    assert not hasattr(Project(), "number")


def test_hr_types_and_corrects_codes(org, login_as):
    """T-239: HR types the company's code in Admin → Projects; capitals and spaces don't count;
    a code another project has, or one that doesn't fit the format, is refused next to the
    field; empty means Code pending; HR may set or correct a code later, and a project keeps a
    code from before that doesn't fit today's format; every change is audited by the code it
    had; listed by code, Code pending last, with a Code filter; admins only (D-217, D-220)."""
    ProjectFactory(code="I-4711", name="Customer Portal")
    old = ProjectFactory(code="PRJ-1", name="From before")  # kept although not I…
    client = login_as(org.hr)
    page = client.get(url(Project, "add")).content.decode()
    assert (
        'name="code"' in page
        and "Type the company" in page
        and FORMAT in page.replace("&quot;", '"')
    )
    base = {"name": "Pilot", "active": "on"}
    for typed, problem in ((" i-4711 ", "I-4711 is already the code of"),
                           ("P-1", '"P-1" is not a project code')):  # fmt: skip
        refused = client.post(url(Project, "add"), {**base, "code": typed})
        assert refused.status_code == 200
        assert problem in refused.content.decode().replace("&quot;", '"')
    assert not Project.objects.filter(name="Pilot").exists()
    client.post(url(Project, "add"), {**base, "code": " i-5000 "})
    pilot = Project.objects.get(name="Pilot")
    assert pilot.code == "I-5000"
    client.post(url(Project, "add"), {"name": "Later", "active": "on", "code": ""})
    later = Project.objects.get(name="Later")
    assert later.code is None and later.code_label == "Code pending"

    client.post(url(Project, "change", later.pk), {"name": "Later", "active": "on",
                                                   "code": "i-6000"})  # fmt: skip
    client.post(url(Project, "change", pilot.pk), {**base, "code": "I-5001"})
    client.post(url(Project, "change", old.pk), {"name": "From before 2", "code": "PRJ-1"})
    assert (Project.objects.get(pk=later.pk).code, Project.objects.get(pk=pilot.pk).code) == (
        "I-6000",
        "I-5001",
    )
    assert Project.objects.get(pk=old.pk).name == "From before 2"
    rows = (
        AuditLog.objects.filter(entity_type="Project")
        .exclude(after__has_key="tasks")
        .order_by("pk")
    )
    assert [(r.action, r.entity_id, (r.before or {}).get("code"), r.after.get("code"))
            for r in rows] == [
        ("CREATE", "I-5000", None, "I-5000"),
        ("CREATE", f"pending #{later.pk}", None, None),
        ("UPDATE", f"pending #{later.pk}", None, "I-6000"),
        ("UPDATE", "I-5000", "I-5000", "I-5001"),
        ("UPDATE", "PRJ-1", None, None),  # only the name changed
    ]  # fmt: skip
    listing = client.get(url(Project, "changelist")).context["cl"].result_list
    assert codes(listing) == ["I-4711", "I-5001", "I-6000", "PRJ-1"]
    ProjectFactory(code=None, name="Waiting")
    pending = client.get(url(Project, "changelist"), {"code": "pending"}).context["cl"]
    assert [p.name for p in pending.result_list] == ["Waiting"]
    assert login_as(org.manager).post(url(Project, "add"), base).status_code == 403


@pytest.mark.django_db(transaction=False)
def test_migration_keeps_every_code(db):
    """T-240: projects/0002 keeps every code as it is and drops the app's numbers; undoing it
    numbers every project again (its I-number when free, else the next one) and gives a Code
    pending project the I-code of its number; doing it again keeps those codes; time entries
    stay on their projects (D-217, D-156)."""
    kept = ProjectFactory(code="I-002", name="Kept")
    odd = ProjectFactory(code="PILOT", name="Odd")
    pending = ProjectFactory(code=None, name="Pending")
    entry = TimeEntryFactory(project=pending, task=task("DEV"))
    with owner_rights():
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")  # no pending checks before ALTER
        executor = MigrationExecutor(connection)
        executor.migrate([("projects", "0001_initial")])
        before = executor.loader.project_state([("projects", "0001_initial")]).apps
        old = before.get_model("projects", "Project").objects.order_by("pk")
        assert list(old.values_list("name", "number", "code")) == [
            ("Kept", 2, "I-002"),
            ("Odd", 3, "PILOT"),
            ("Pending", 4, "I-004"),
        ]
        executor = MigrationExecutor(connection)
        executor.migrate([("projects", "0002_company_codes")])
    assert codes(Project.objects.order_by("pk")) == ["I-002", "PILOT", "I-004"]
    assert TimeEntry.objects.get(pk=entry.pk).project_id == pending.pk
    assert {kept.pk, odd.pk, pending.pk} == set(Project.objects.values_list("pk", flat=True))


def test_project_search(org, login_as, fixed_now):
    """T-241: the search matches the code (also without capitals and spaces) or the name,
    partial; inactive projects never show (reports also offer them, D-161), a merged one never;
    sorted by code, Code pending last; "No matching project" (D-157, D-217, D-219)."""
    ProjectFactory(code=None, name="Portal Admin")
    portal = ProjectFactory(code="I-4711", name="Customer Portal")
    ProjectFactory(code="I-0457", name="Mobile App")
    ProjectFactory(code="I-9034", name="Data Warehouse")
    ProjectFactory(code="I-3592", name="Old Portal", active=False)
    ProjectFactory(code=None, name="Portal copy", active=False, merged_into=portal)
    assert codes(search_projects("portal")) == ["I-4711", None]
    assert codes(search_projects("  PORTAL ")) == ["I-4711", None]
    assert codes(search_projects("i-47")) == ["I-4711"]
    assert codes(search_projects(" I-0457 ")) == ["I-0457"]
    assert codes(search_projects("4711")) == ["I-4711"]
    assert codes(search_projects("ware")) == ["I-9034"]
    assert codes(search_projects("")) == ["I-0457", "I-4711", "I-9034", None]
    assert codes(search_projects("portal", include_inactive=True)) == ["I-3592", "I-4711", None]
    assert search_projects("zzz") == [] and search_projects("old portal") == []
    ProjectFactory(code="IX12B", name="Pilot")
    assert codes(search_projects("ix 12")) == ["IX12B"]  # the code without spaces

    client = login_as(org.dev1)
    found = client.get(reverse("timesheet_projects", args=[WEEK]), {"q": "portal"})
    html = found.content.decode()
    assert found.status_code == 200 and "Matching projects" in html
    assert html.index('data-label="I-4711 Customer Portal"') < html.index(
        'data-label="Portal Admin (Code pending)"'
    )
    assert 'role="option"' in html and "Old Portal" not in html and "Portal copy" not in html
    empty = client.get(reverse("timesheet_projects", args=[WEEK]), {"q": "zzz"}).content.decode()
    assert "No matching project" in empty and 'data-value="add-other"' in empty
    page = client.get(reverse("timesheet_week", args=[WEEK])).content.decode()
    projects_url = reverse("timesheet_projects", args=[WEEK])
    assert f'data-projects-url="{projects_url}"' in page and 'role="combobox"' in page


@pytest.mark.django_db(databases=["default", "payroll"])
def test_recent_projects(org, make_week, project, login_as, fixed_now):
    """T-242: with an empty box the week owner's active projects of the 4 weeks before the week
    come first, sorted by code, then the other active projects; Edit directly and the
    Approvals edit list the employee's projects, not the manager's; each list is refused to
    whoever can't use that editor (D-158, D-217)."""
    mobile = ProjectFactory(code="I-005", name="Mobile App")
    warehouse = ProjectFactory(code="I-003", name="Data Warehouse")
    too_old = ProjectFactory(code="I-004", name="Cloud Migration")
    closed = ProjectFactory(code="I-008", name="Legacy Billing")
    managers = ProjectFactory(code="I-007", name="Internal Operations")
    ProjectFactory(code="I-006", name="CRM Rollout")

    def book(employee, day, booked):
        start = week_start_for(day)
        sheet = Timesheet.objects.filter(employee=employee, week_start=start).first()
        sheet = sheet or TimesheetFactory(employee=employee, week_start=start)
        TimeEntryFactory(timesheet=sheet, work_date=day, project=booked)

    book(org.dev1, date(2026, 10, 12), mobile)  # last week
    book(org.dev1, date(2026, 9, 21), warehouse)  # 4 weeks back: Sep 20 – Sep 26
    book(org.dev1, date(2026, 9, 14), too_old)  # 5 weeks back
    book(org.dev1, date(2026, 10, 13), closed)
    book(org.dev1, date(2026, 10, 19), project)  # this week: not "before" it
    book(org.manager, date(2026, 10, 12), managers)
    closed.active = False
    closed.save()

    assert codes(recent_projects(org.dev1, WEEK)) == ["I-003", "I-005"]
    groups = project_options("", org.dev1, WEEK)
    assert [(heading, codes(projects)) for heading, projects in groups] == [
        ("Your recent projects", ["I-003", "I-005"]),
        ("All active projects", ["I-001", "I-004", "I-006", "I-007"]),
    ]
    assert [h for h, _ in project_options("mobile", org.dev1, WEEK)] == ["Matching projects"]
    html = login_as(org.dev1).get(reverse("timesheet_projects", args=[WEEK])).content.decode()
    assert html.index("Your recent projects") < html.index("I-003</span> Data Warehouse")
    assert html.index("I-005</span> Mobile App") < html.index("All active projects")

    change = raise_request(org.dev1, LAST_WEEK, "Monday is wrong", now=fixed_now)
    edit_list = reverse("request_projects", args=[change.pk])
    manager = login_as(org.manager)
    groups = manager.get(edit_list).context["groups"]
    assert groups[0][0] == "Your recent projects"
    assert codes(groups[0][1]) == ["I-003", "I-004"]  # DEV1's 4 weeks before Oct 11
    make_week(org.dev2, PERIOD)
    approval_list = reverse("approval_week_projects", args=[PERIOD, "DEV2", PERIOD])
    assert manager.get(approval_list).status_code == 200
    assert "Your recent projects" not in manager.get(approval_list).content.decode()

    assert login_as(org.dev2).get(edit_list).status_code == 403
    assert login_as(org.ops_manager).get(approval_list).status_code == 403
    dev1 = login_as(org.dev1)
    assert dev1.get(reverse("timesheet_projects", args=[LAST_WEEK])).status_code == 403  # locked
    assert dev1.post(reverse("timesheet_projects", args=[WEEK])).status_code == 405
