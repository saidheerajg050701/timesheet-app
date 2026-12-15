"""A missing project, added while entering a timesheet (Change 20, D-218)."""

import re
from datetime import date, timedelta

import time_machine
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.services.permissions import can_add_project
from apps.notifications.models import EmailLog
from apps.notifications.services import messages
from apps.notifications.services.send import ALREADY_SENT, deliver
from apps.projects.models import Project, Task
from apps.projects.services.added_projects import similar_projects
from apps.timesheets.models import TimeEntry
from tests.factories import EmployeeFactory, ProjectFactory, UserFactory, task
from tests.forms import form, work

WEEK = date(2026, 10, 18)  # the open week at fixed_now
MONDAY = WEEK + timedelta(days=1)
ADD = reverse("project_add")


def options(client, text, name="timesheet_projects", *args):
    return client.get(reverse(name, args=args or [WEEK]), {"q": text}).content.decode()


def add(client, **data):
    return client.post(ADD, {"where": "own", **data})


def added(response):
    """The new project of a successful add (the answer project_search.js reads)."""
    found = re.search(r'data-role="project-added" data-value="(\d+)"', response.content.decode())
    return Project.objects.get(pk=found[1]) if found else None


def test_the_list_offers_to_add(org, project, login_as, settings, fixed_now):
    """T-453: in every week grid the search list ends with "Not in the list?": "Add project with
    code X" when the typed text is a valid code nobody has, and "Other – project not in the
    list" always — both together; with each listed project's tasks; Reports' project search
    offers neither; with the daily limit reached, a note instead (D-218)."""
    client = login_as(org.dev1)
    html = options(client, "i-7781")
    assert "No matching project" in html and "Not in the list?" in html
    assert 'data-add="code" data-code="I-7781"' in html and "Add project with code" in html
    assert 'data-value="add-other"' in html and "Other – project not in the list" in html
    assert 'type="application/json"' in html and f'"{project.pk}": [["{task("PLN").pk}"' in html
    taken = options(client, "I-001")
    assert 'data-label="I-001 Customer Portal"' in taken and 'data-add="code"' not in taken
    assert 'data-value="add-other"' in taken
    assert 'data-add="code"' not in options(client, "portal")  # not a code
    report = client.get(reverse("report_projects"), {"q": "i-7781"}).content.decode()
    assert "Not in the list?" not in report and "data-add" not in report

    from apps.timesheets.services.changes import raise_request

    change = raise_request(org.dev1, WEEK - timedelta(weeks=1), "Wrong", now=fixed_now)
    edit = options(login_as(org.manager), "i-7781", "request_projects", change.pk)
    assert 'data-code="I-7781"' in edit  # Edit directly too (and the Approvals edit)
    page = login_as(org.dev1).get(reverse("timesheet_week", args=[WEEK])).content.decode()
    assert f'data-add-url="{ADD}?where=own"' in page and 'data-role="project-add"' in page

    settings.PROJECT_ADDS_PER_DAY = 1
    ProjectFactory(code=None, added_by=org.dev1, added_at=fixed_now)
    limited = options(login_as(org.dev1), "i-7781")
    assert 'data-role="add-limit"' in limited and "data-add" not in limited
    assert "You have added 1 project today" in limited


def test_add_a_project_by_code_or_as_other(org, project, login_as, fixed_now):
    """T-454: "Add project with code X" asks for a name and an optional description; the new
    project is active at once with the code as typed (capitals, no spaces), allows the standard
    task list (every active task), has no budget, records who added it and when, is audited and
    found by everyone's search; the employee books a row to it and saves the week. "Other" adds
    a project with Code pending. A manager may add one from Edit directly (D-218)."""
    client = login_as(org.dev1)
    page = client.get(ADD, {"code": " i-7781", "where": "own", "combo": "add-row-project"})
    html = page.content.decode()
    assert page.status_code == 200 and "New project with code <strong>I-7781</strong>" in html
    assert 'id="add-row-project-add-name"' in html and 'name="' not in html  # never posted
    response = add(client, code="i-7781 ", name="  Warehouse   audit ",
                   description="Yearly stock count.")  # fmt: skip
    new = added(response)
    assert (new.code, new.name, new.description) == ("I-7781", "Warehouse audit",
                                                     "Yearly stock count.")  # fmt: skip
    assert new.active and new.budget is None and new.reviewed_at is None
    assert (new.added_by, new.added_at) == (org.dev1, fixed_now)
    assert set(new.tasks.all()) == set(Task.objects.filter(active=True))
    assert 'data-label="I-7781 Warehouse audit"' in response.content.decode()
    row = AuditLog.objects.get(entity_type="Project", action="CREATE")
    assert (row.entity_id, row.actor) == ("I-7781", org.dev1)
    assert row.after == {
        "id": new.pk,
        "code": "I-7781",
        "name": "Warehouse audit",
        "description": "Yearly stock count.",
        "added_by": "DEV1",
        "where": "own week",
        "tasks": sorted(t.code for t in new.tasks.all()),
    }
    assert 'data-label="I-7781 Warehouse audit"' in options(login_as(org.dev2), "warehouse")

    client = login_as(org.dev1)
    row_html = client.get(reverse("timesheet_row", args=[WEEK]),
                          {"category": "PROJECT", "project": new.pk, "task": "DEV"})  # fmt: skip
    assert row_html.status_code == 200
    saved = client.post(reverse("timesheet_week", args=[WEEK]),
                        form(work(MONDAY, "09:00", "12:00", new)))  # fmt: skip
    assert saved.status_code == 302
    assert TimeEntry.objects.get(timesheet__employee=org.dev1).project == new

    other = added(add(client, name="Office move"))
    assert other.code is None and str(other) == "Office move (Code pending)"
    assert AuditLog.objects.get(entity_id=f"pending #{other.pk}").after["code"] is None

    from apps.timesheets.services.changes import raise_request

    raise_request(org.dev1, WEEK - timedelta(weeks=1), "Wrong", now=fixed_now)
    by_manager = added(login_as(org.manager).post(ADD, {"where": "edit", "name": "Fair stand"}))
    assert by_manager.added_by == org.manager
    assert AuditLog.objects.get(entity_id=f"pending #{by_manager.pk}").after["where"] == (
        "Edit directly"
    )


def test_what_is_refused(org, project, login_as, client, settings, fixed_now):
    """T-455: refused, nothing added: a code that a project has, however written (the answer
    offers that project instead — or says it is closed); a code that doesn't fit the format; no
    name, a name over 120 or a description over 500 characters; over the daily limit when one is
    set (per person and day in the company's time zone; 0 or empty = no limit); without a login;
    any method but GET and POST; and nobody inactive may add (D-218)."""
    dev1 = login_as(org.dev1)
    same = add(dev1, code=" i-001", name="Portal again").content.decode()
    assert "<strong>I-001</strong> is already the code of" in same
    assert f'data-add-action="use" data-value="{project.pk}"' in same
    assert dev1.get(ADD, {"code": "i-001"}).content.decode() == (
        'I-001 is already the code of "Customer Portal".'
    )
    ProjectFactory(code="I-3592", name="Legacy", active=False)
    closed = add(dev1, code="I-3592", name="Legacy").content.decode()
    assert "It is closed: ask HR to open it again." in closed and "data-add-action" not in closed
    for data, problem in (
        ({"code": "P-1", "name": "X"}, '"P-1" is not a project code'),
        ({"name": "   "}, "Type the project's name."),
        ({"name": "n" * 121}, "The name is too long: at most 120 characters."),
        ({"name": "Ok", "description": "d" * 501}, "The description is too long"),
    ):
        refused = add(dev1, **data)
        assert refused.status_code == 400 and problem in refused.content.decode(), data
    assert Project.objects.count() == 2

    for n in range(3):  # no limit: the default
        assert added(add(dev1, name=f"Free {n}", confirmed="1"))
    settings.PROJECT_ADDS_PER_DAY = 4
    assert added(add(dev1, name="Fourth", confirmed="1"))
    over = add(dev1, name="Fifth", confirmed="1")
    assert over.status_code == 400
    assert over.content.decode().startswith("You have added 4 projects today")
    assert dev1.get(ADD).status_code == 400
    still = add(dev1, code="i-001", name="Portal again")  # its project is offered all the same
    assert still.status_code == 200 and "is already the code of" in still.content.decode()
    assert added(add(login_as(org.dev2), name="Someone else's", confirmed="1"))
    with time_machine.travel(fixed_now + timedelta(hours=14), tick=False):  # 00:00 next day
        assert added(add(login_as(org.dev1), name="Next day", confirmed="1"))

    client.logout()
    assert client.post(ADD, {"name": "Anonymous"}).url.startswith(reverse("login"))
    assert client.get(ADD).url.startswith(reverse("login"))
    assert login_as(org.dev1).put(ADD).status_code == 405
    assert not can_add_project(EmployeeFactory(status="INACTIVE"))
    assert not Project.objects.filter(name__in=["Anonymous", "Fifth"]).exists()


def test_similar_projects_come_first(org, project, login_as, fixed_now):
    """T-456: before adding, active projects with a similar name are offered: the same words in
    any order, one name inside the other, or nearly the same spelling — most alike first, never
    a closed or merged one; the person uses one, or adds theirs anyway (D-218)."""
    warehouse = ProjectFactory(code="I-002", name="Data Warehouse")
    ProjectFactory(code="I-003", name="Mobile App")
    ProjectFactory(code="I-004", name="Old Portal", active=False)
    ProjectFactory(code=None, name="Customer Portal 2", active=False, merged_into=project)
    assert similar_projects("customer PORTAL") == [project]
    assert similar_projects("Portal, Customer") == [project]
    assert similar_projects("portal") == [project]
    assert similar_projects("Data Warehose") == [warehouse]
    assert similar_projects("Payroll") == similar_projects("") == []

    client = login_as(org.dev1)
    answer = add(client, name="Portal customer")
    html = answer.content.decode()
    assert answer.status_code == 200 and "These projects look like yours" in html
    assert f'data-value="{project.pk}"' in html and 'data-add-action="add-anyway"' in html
    assert not Project.objects.filter(name="Portal customer").exists()
    assert added(add(client, name="Portal customer", confirmed="1")).name == "Portal customer"


def test_hr_hears_of_a_new_project(
    org, login_as, mail_on, settings, django_capture_on_commit_callbacks, fixed_now
):
    """T-457: every other active HR admin with a login gets "New project to review" — who added it,
    from which grid, the code or "Code pending", the name and description, and a link to
    Projects to review; never pay; built from the audit row after the commit, once; not at all
    with NOTIFY_HR_OF_NEW_PROJECTS off (D-218, D-175)."""
    UserFactory(employee=org.hr)
    UserFactory(employee=org.ceo)
    client = login_as(org.dev1)
    with django_capture_on_commit_callbacks(execute=True):
        add(client, code="I-7781", name="Warehouse audit", description="Stock count.")
    assert sorted(m.to[0] for m in mail_on) == sorted([org.ceo.email, org.hr.email])
    email = mail_on[0]
    assert email.subject == "New project to review: Warehouse audit"
    assert "John Kim (DEV1) added a project" in email.body and "(own week)" in email.body
    assert "I-7781 Warehouse audit" in email.body and "Stock count." in email.body
    assert "/admin/projects/project/review/" in email.body
    assert "$" not in email.body and "salary" not in email.body.lower()
    row = AuditLog.objects.get(entity_type="Project", action="CREATE")
    for again in messages.project_added_emails(row.pk):
        assert deliver(again) == ALREADY_SENT
    assert EmailLog.objects.filter(kind="PROJECT_ADDED").count() == 2

    with django_capture_on_commit_callbacks(execute=True):
        add(client, name="Office move")
    assert "Code pending Office move" in mail_on[-1].body
    settings.NOTIFY_HR_OF_NEW_PROJECTS = False
    with django_capture_on_commit_callbacks(execute=True):
        add(client, name="Quiet one", confirmed="1")
    assert len(mail_on) == 4 and Project.objects.filter(name="Quiet one").exists()
    settings.NOTIFY_HR_OF_NEW_PROJECTS = True
    with django_capture_on_commit_callbacks(execute=True):
        add(login_as(org.hr), name="HR's own", confirmed="1")
    assert [m.to for m in mail_on[4:]] == [[org.ceo.email]]  # not to who added it
