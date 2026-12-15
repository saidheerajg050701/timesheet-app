"""HR's review of tasks, making one available on all projects, merging a duplicate, and the
standard task list (Change 21, D-223, D-225, D-227)."""

import re
from datetime import date, datetime, timedelta
from html import unescape
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.services.permissions import can_review_projects
from apps.payroll.models import PayrollAdjustment, PayrollRegister, PayrollRegisterLine, PayrollWeek
from apps.payroll.services.export import export_period, mark_paid
from apps.projects.models import Project, Task
from apps.projects.services import merge
from apps.projects.services.added_projects import add_project
from apps.projects.services.project_admin import save_task
from apps.projects.services.review import tasks_to_review
from apps.timesheets.models import PeriodApproval, TimeEntry, Timesheet
from tests.directory.integration.test_data_import import csv_of, load, upload
from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory, task
from tests.forms import form, work
from tests.payroll.integration.test_adjustments import payroll  # noqa: F401 — the fixture

TZ = ZoneInfo("America/Chicago")
NOW = datetime(2026, 10, 21, 10, 0, tzinfo=TZ)  # fixed_now
PAID = date(2026, 9, 13)  # weeks Sep 13 + Sep 20
WEEK = date(2026, 10, 18)  # the open week at NOW
REVIEW = reverse("admin:projects_task_review")


def admin_url(view, *args):
    return reverse(f"admin:projects_task_{view}", args=args)


def added_task(name, by, project, now, code=None, order=100):
    """A task `by` added on `project` from a week grid (D-224)."""
    new = Task.objects.create(code=code, name=name, added_by=by, added_at=now, added_on=project,
                              standard=False, sort_order=order)  # fmt: skip
    project.tasks.add(new)
    return new


def test_tasks_to_review(org, project, login_as, fixed_now):
    """T-473: Admin → Tasks → Tasks to review lists every active task someone added from a week
    grid that HR hasn't reviewed, and every active task with Code pending — with who added it,
    when, on which project, where it is allowed, the counted hours logged on it and the number
    of people; Mark reviewed is audited once, and a Code pending task stays listed until it has
    a code; HR sets, corrects or clears a code on the task's page (refused when another task has
    it or it doesn't fit the format; audited); "Make available on all projects" shows what it
    adds, puts the task on every active project and on the standard list (audited); closed and
    merged tasks are not listed; HR admins only (D-225, D-223, D-213)."""
    by_dev1 = added_task("Data migration", org.dev1, project, fixed_now, code="DM", order=100)
    pending = added_task("Office move", org.dev2, project, fixed_now, order=110)
    by_hr = Task.objects.create(name="Board pack", sort_order=120, standard=False)  # Admin
    Task.objects.create(code="RV", name="Reviewed", added_by=org.dev1, reviewed_by=org.hr,
                        reviewed_at=fixed_now, sort_order=130)  # fmt: skip
    Task.objects.create(name="Closed", active=False)
    Task.objects.create(name="Merged", active=False, merged_into=task("DEV"))
    sheet = TimesheetFactory(employee=org.dev2, week_start=WEEK)
    for day in (1, 2):
        TimeEntryFactory(timesheet=sheet, work_date=WEEK + timedelta(days=day), project=project,
                         task=pending)  # fmt: skip
    TimeEntryFactory(project=project, task=pending, timesheet__employee=org.dev1)
    org.dev2.end_date = WEEK + timedelta(days=1)  # Tuesday's hours count nowhere (D-213)
    org.dev2.save()

    rows = tasks_to_review()
    assert [r.task for r in rows] == [by_dev1, pending, by_hr]  # in list order
    assert [(r.minutes, r.people) for r in rows] == [(0, 0), (480 + 480, 2), (0, 0)]
    assert rows[1].projects == [project] and rows[2].projects == []
    client = login_as(org.hr)
    page = unescape(client.get(REVIEW).content.decode())
    assert "Data migration" in page and "DEV2 Sara Ng" in page and "16.00" in page
    assert "I-001 Customer Portal" in page and page.count('id="reviewed-') == 3
    assert "Set code" in page and page.count('id="everywhere-') == page.count('id="merge-') == 3
    listing = client.get(admin_url("changelist")).content.decode()
    assert 'id="tasks-to-review-link"' in listing and "Tasks to review (3)" in listing

    reviewed = admin_url("reviewed", by_dev1.pk)
    assert client.get(reviewed).status_code == 405
    for _ in range(2):
        assert client.post(reviewed).url == REVIEW
    by_dev1.refresh_from_db()
    assert (by_dev1.reviewed_by, by_dev1.reviewed_at) == (org.hr, fixed_now)
    marks = AuditLog.objects.filter(entity_type="Task", action="UPDATE")
    assert [(r.entity_id, r.before, r.after) for r in marks] == [
        ("DM", {"reviewed": False}, {"reviewed": True})
    ]
    client.post(admin_url("reviewed", pending.pk))
    assert [r.task for r in tasks_to_review()] == [pending, by_hr]  # still Code pending

    change = {"name": "Office move", "description": "", "active": "on", "sort_order": "110"}
    for code, problem in (
        ("d m", 'DM is already the code of "Data migration".'),
        ("O-M", '"O-M" is not a task code. A code has 2 to 10 letters or digits (e.g. DEV).'),
    ):
        refused = client.post(admin_url("change", pending.pk), {**change, "code": code})
        assert problem in unescape(refused.content.decode()), code
    saved = client.post(admin_url("change", pending.pk), {**change, "code": " om "})
    assert saved.status_code == 302
    pending.refresh_from_db()
    assert pending.code == "OM" and [r.task for r in tasks_to_review()] == [by_hr]
    row = AuditLog.objects.filter(entity_type="Task").latest("pk")
    assert (row.entity_id, row.before, row.after) == (
        f"pending #{pending.pk}",
        {"code": None},
        {"code": "OM"},
    )
    client.post(admin_url("change", pending.pk), {**change, "code": ""})  # cleared again
    assert [r.task for r in tasks_to_review()] == [pending, by_hr]

    other = ProjectFactory(code="I-002", name="Mobile App")
    ProjectFactory(code="I-003", name="Closed project", active=False)
    preview = unescape(client.get(admin_url("everywhere", by_dev1.pk)).content.decode())
    assert "1 project will also allow it: I-002 Mobile App" in preview
    assert "It joins the standard task list." in preview
    done = client.post(admin_url("everywhere", by_dev1.pk))
    assert done.url == REVIEW
    by_dev1.refresh_from_db()
    assert by_dev1.standard and by_dev1 in other.tasks.all()
    assert not Project.objects.get(code="I-003").tasks.filter(pk=by_dev1.pk).exists()
    assert by_dev1 in ProjectFactory(code="I-004").tasks.all()  # and on projects added later
    row = AuditLog.objects.filter(entity_type="Task", entity_id="DM").latest("pk")
    assert (row.before, row.after) == (
        {"standard": False},
        {"standard": True, "projects_added": ["I-002"]},
    )
    Task.objects.filter(pk=by_hr.pk).update(active=False)
    closed = unescape(client.post(admin_url("everywhere", by_hr.pk)).content.decode())
    assert '"Board pack" is closed or merged: open it again first.' in closed
    assert not Task.objects.get(pk=by_hr.pk).standard

    for person in (org.dev1, org.manager):
        assert not can_review_projects(person)
        assert login_as(person).get(REVIEW).status_code == 403
        assert login_as(person).post(admin_url("reviewed", pending.pk)).status_code == 403
        assert login_as(person).post(admin_url("everywhere", pending.pk)).status_code == 403


def merge_url(item):
    return admin_url("merge", item.pk)


def test_merge_moves_entries_and_nothing_else(
    org,
    project,
    payroll,  # noqa: F811
    login_as,
    make_week,
    fixed_now,
):
    """T-474: merging a task moves every time entry of it to the chosen task and changes nothing
    else — minutes, times, days, projects, reasons, week status, submission, approvals, payroll
    weeks, adjustments and paid registers stay exactly as they were; every project that allowed
    the duplicate, or has entries with it, also allows the chosen task; the duplicate is closed,
    points to it, leaves the projects' lists and frees its code, which HR can then give to
    another task; the preview shows what moves; the audit rows say it all; merging into itself,
    into a closed or merged task, or a task merged already, is refused; a week still open in a
    browser that saves the merged task saves the chosen one (D-225)."""
    payroll.approved(org.dev1, PAID)
    batch = export_period(PAID, system_actor="test", at=NOW)
    mark_paid(batch, system_actor="test", at=NOW)
    source = added_task("Data migr.", org.dev1, project, fixed_now, code="DMIG")
    TimeEntry.objects.filter(timesheet__employee=org.dev1).update(task=source)
    make_week(org.dev2, WEEK, status="DRAFT", days=2)
    mobile = ProjectFactory(code="I-002", name="Mobile App", tasks=[task("DEV")])
    TimeEntry.objects.filter(timesheet__employee=org.dev2).update(task=source, project=mobile)
    target = Task.objects.create(code="DM", name="Data migration", sort_order=110)

    def frozen():
        entries = [
            {k: v for k, v in e.items() if k != "task_id"}
            for e in TimeEntry.objects.order_by("pk").values()
        ]
        models = (Timesheet, PeriodApproval, PayrollWeek, PayrollAdjustment, PayrollRegister,
                  PayrollRegisterLine)  # fmt: skip
        return entries, [list(m.objects.order_by("pk").values()) for m in models]

    before = frozen()
    moved = list(TimeEntry.objects.filter(task=source).values_list("pk", flat=True))
    assert len(moved) == 12  # two paid weeks of DEV1, two days of DEV2's open week

    client = login_as(org.hr)
    page = client.get(merge_url(source)).content.decode()
    assert "DM Data migration" in page and 'id="merge-plan"' not in page
    preview = unescape(client.get(merge_url(source), {"into": target.pk}).content.decode())
    assert "12 entries, 96.00 hours, to DM Data migration" in preview
    assert "DEV1 John Kim, DEV2 Sara Ng" in preview and "2026-09-13, 2026-09-20" in preview
    assert "also allow Data migration: I-001 Customer Portal, I-002 Mobile App" in preview
    assert TimeEntry.objects.filter(task=source).count() == 12

    done = client.post(merge_url(source), {"into": target.pk})
    assert done.url == REVIEW
    assert frozen() == before
    assert set(TimeEntry.objects.filter(task=target).values_list("pk", flat=True)) == set(moved)
    assert target in project.tasks.all() and target in mobile.tasks.all()
    source.refresh_from_db()
    assert (source.code, source.active, source.merged_into) == (None, False, target)
    assert not source.projects.exists()
    row = AuditLog.objects.get(entity_type="Task", entity_id="DMIG")
    assert row.actor == org.hr and row.before == {"code": "DMIG", "active": True,
                                                   "projects": ["I-001"]}  # fmt: skip
    assert row.after == {**row.after, "merged_into": "DM", "code_freed": "DMIG",
                         "people": ["DEV1", "DEV2"],
                         "projects_now_allowing_target": ["I-001", "I-002"]}  # fmt: skip
    assert sorted(row.after["entries"]) == sorted(moved) and row.after["minutes"] == 96 * 60
    target_row = AuditLog.objects.get(entity_type="Task", entity_id="DM")
    assert target_row.after == {"allowed_on": ["I-001", "I-002"], "merged_from": "DMIG"}
    freed = Task.objects.create(name="Gets the freed code")
    freed.code = "dmig"
    save_task(org.hr, freed)  # the freed code can go to another task
    assert Task.objects.get(pk=freed.pk).code == "DMIG"

    again = unescape(client.post(merge_url(source), {"into": target.pk}).content.decode())
    assert "was already merged into another task" in again
    closed = Task.objects.create(code="CL", name="Closed", active=False)
    other = Task.objects.create(code="OT", name="Other")
    refusals = (
        (other, "can't be merged into itself"),
        (closed, '"Closed" is closed'),
        (source, "was merged into another task: choose that one"),
    )
    for into, problem in refusals:
        answer = client.post(merge_url(other), {"into": into.pk}).content.decode()
        assert problem in unescape(answer), problem
    assert "Choose the task to merge into." in (
        client.get(merge_url(other), {"into": "999999"}).content.decode()
    )
    with pytest.raises(ValidationError, match="closed"):
        merge.merge_task(org.hr, other, closed)
    assert Task.objects.get(pk=other.pk).active
    assert login_as(org.manager).post(merge_url(other), {"into": target.pk}).status_code == 403

    dev2 = login_as(org.dev2)  # DEV2's week was drawn before the merge: it posts the old task
    typed = form(work(WEEK + timedelta(days=3), "09:00", "12:00", mobile, task=str(source.pk)))
    assert dev2.post(reverse("timesheet_week", args=[WEEK]), typed).status_code == 302
    assert set(TimeEntry.objects.filter(timesheet__employee=org.dev2).values_list(
        "task", flat=True)) == {target.pk}  # fmt: skip


def test_new_projects_start_with_the_standard_tasks(org, project, login_as, fixed_now):
    """T-476: a new project starts with the standard tasks — Admin → Add project ticks them, a
    project an employee adds gets them, a new project in a file without allowed tasks gets them
    — never a task someone added on one project, until HR makes it available on all projects;
    the nine tasks are standard, and Admin → Add task ticks Standard (D-223, D-149)."""
    niche = added_task("Data migration", org.dev1, project, fixed_now)
    standard = set(Task.objects.filter(standard=True))
    assert {t.code for t in standard} == {"PLN", "DES", "DEV", "TST", "REL", "SUP", "SEC", "DOC",
                                          "MTG"}  # fmt: skip
    client = login_as(org.hr)
    form_page = client.get(reverse("admin:projects_project_add"))
    assert set(form_page.context["adminform"].form.initial["tasks"]) == standard
    task_form = client.get(reverse("admin:projects_task_add")).content.decode()
    assert re.search(r'name="standard"[^>]*checked', task_form)
    by_dev2 = add_project(org.dev2, name="Office move", confirmed=True, now=fixed_now).project
    assert set(by_dev2.tasks.all()) == standard
    load(client, "projects", csv_of("name,code", "Fresh Start,I-7001"))
    assert set(Project.objects.get(code="I-7001").tasks.all()) == standard
    assert niche not in by_dev2.tasks.all()


def test_projects_file_and_task_codes(org, login_as, fixed_now):
    """T-477: the projects file's allowed_tasks are the company's task codes — capitals and
    spaces don't matter, as in Admin; an unknown code is refused; a task still Code pending
    can't be named in a file, so it stays allowed on a project whose tasks the file sets; the
    preview names it "Data migration (Code pending)" (D-227, D-226)."""
    portal = ProjectFactory(code="I-001", name="Customer Portal")
    pending = added_task("Data migration", org.dev1, portal, fixed_now)
    client = login_as(org.hr)
    preview = load(client, "projects", csv_of("name,code,allowed_tasks",
                                              "Customer Portal,I-001,dev; Tst"))  # fmt: skip
    ((label, kind, changed),) = preview.changes
    assert (label, kind) == ("I-001 Customer Portal", "updated")
    assert changed["allowed_tasks"][1] == "DEV, Data migration (Code pending), TST"
    assert set(portal.tasks.all()) == {task("DEV"), task("TST"), pending}
    errors = upload(client, "projects", csv_of("name,allowed_tasks", "X,dev;zz")).context["errors"]
    assert errors == ["Line 2: task ZZ does not exist."]
