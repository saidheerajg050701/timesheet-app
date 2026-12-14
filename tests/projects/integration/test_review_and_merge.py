"""HR's review of projects and merging a duplicate (Change 20, D-219)."""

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
from apps.projects.models import Project
from apps.projects.services import merge
from apps.projects.services.project_admin import save_project
from apps.projects.services.review import projects_to_review
from apps.timesheets.models import PeriodApproval, TimeEntry, Timesheet
from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory, task
from tests.forms import form, work
from tests.payroll.integration.test_adjustments import payroll  # noqa: F401 — the fixture

TZ = ZoneInfo("America/Chicago")
NOW = datetime(2026, 10, 21, 10, 0, tzinfo=TZ)  # fixed_now
PAID = date(2026, 9, 13)  # weeks Sep 13 + Sep 20
WEEK = date(2026, 10, 18)  # the open week at NOW
REVIEW = reverse("admin:projects_project_review")


def merge_url(project):
    return reverse("admin:projects_project_merge", args=[project.pk])


def test_projects_to_review(org, project, login_as, fixed_now):
    """T-458: Admin → Projects → Projects to review lists every active project someone added
    from a week grid that HR hasn't reviewed, and every active project with Code pending —
    with who added it, when, the counted hours logged on it and the number of people; Mark
    reviewed is audited once, and a Code pending project stays listed until it has a code;
    closed and merged projects are not listed; HR admins only (D-219, D-213)."""
    by_dev1 = ProjectFactory(code="I-7781", name="Warehouse audit", added_by=org.dev1,
                             added_at=fixed_now)  # fmt: skip
    pending = ProjectFactory(code=None, name="Office move", added_by=org.dev2, added_at=fixed_now)
    by_hr = ProjectFactory(code=None, name="Board pack")  # Admin, without a code
    ProjectFactory(code="I-7782", name="Reviewed", added_by=org.dev1, reviewed_by=org.hr,
                   reviewed_at=fixed_now)  # fmt: skip
    ProjectFactory(code=None, name="Closed", active=False)
    ProjectFactory(code=None, name="Merged", active=False, merged_into=project)
    sheet = TimesheetFactory(employee=org.dev2, week_start=WEEK)
    for day in (1, 2):
        TimeEntryFactory(timesheet=sheet, work_date=WEEK + timedelta(days=day), project=pending)
    TimeEntryFactory(project=pending, timesheet__employee=org.dev1)
    org.dev2.end_date = WEEK + timedelta(days=1)  # Tuesday's hours count nowhere (D-213)
    org.dev2.save()

    rows = projects_to_review()
    assert [r.project for r in rows] == [by_dev1, by_hr, pending]  # by code, pending by name
    assert [(r.minutes, r.people) for r in rows] == [(0, 0), (0, 0), (480 + 480, 2)]
    client = login_as(org.hr)
    page = client.get(REVIEW).content.decode()
    assert "Warehouse audit" in page and "DEV2 Sara Ng" in page and "16.00" in page
    assert page.count('id="reviewed-') == 3 and "Set code" in page and ">Reviewed</a>" not in page
    listing = client.get(reverse("admin:projects_project_changelist")).content.decode()
    assert 'id="projects-to-review-link"' in listing and "Projects to review (3)" in listing

    reviewed = reverse("admin:projects_project_reviewed", args=[by_dev1.pk])
    assert client.get(reviewed).status_code == 405
    for _ in range(2):
        assert client.post(reviewed).url == REVIEW
    by_dev1.refresh_from_db()
    assert (by_dev1.reviewed_by, by_dev1.reviewed_at) == (org.hr, fixed_now)
    marks = AuditLog.objects.filter(entity_type="Project", action="UPDATE")
    assert [(r.entity_id, r.before, r.after) for r in marks] == [
        ("I-7781", {"reviewed": False}, {"reviewed": True})
    ]
    client.post(reverse("admin:projects_project_reviewed", args=[pending.pk]))
    assert [r.project for r in projects_to_review()] == [by_hr, pending]  # still Code pending
    pending.refresh_from_db()
    pending.code = "I-7790"
    save_project(org.hr, pending)
    assert [r.project for r in projects_to_review()] == [by_hr]

    assert not can_review_projects(org.manager) and can_review_projects(org.hr)
    manager = login_as(org.manager)
    for address in (REVIEW, reviewed, merge_url(by_hr)):
        assert manager.get(address).status_code == 403
        assert manager.post(address).status_code == 403


@pytest.mark.django_db(databases=["default", "payroll"])
def test_merge_moves_entries_and_nothing_else(
    org,
    project,
    payroll,  # noqa: F811
    login_as,
    make_week,
    fixed_now,
):
    """T-459: merging moves every time entry of a project to the chosen one and changes nothing
    else — minutes, times, days, tasks, reasons, week status, submission, approvals, payroll
    weeks, adjustments and paid registers stay exactly as they were; the chosen project also
    allows the tasks those entries use; the merged project is closed, points to it and frees
    its code, which HR can then give to it; the preview shows what moves; one audit row says
    it all (and one for the tasks); merging into itself, into a closed or merged project, or a
    project merged already, is refused (D-219)."""
    payroll.approved(org.dev1, PAID)
    batch = export_period(PAID, system_actor="test", at=NOW)
    mark_paid(batch, system_actor="test", at=NOW)
    TimeEntry.objects.filter(timesheet__employee=org.dev1).filter(
        work_date=PAID + timedelta(days=1)
    ).update(task=task("TST"))
    make_week(org.dev2, WEEK, status="DRAFT")
    source = project  # I-001 Customer Portal: the duplicate
    target = ProjectFactory(code="I-0457", name="Customer Portal (real)", tasks=[task("DEV")])

    def frozen():
        entries = [
            {k: v for k, v in e.items() if k != "project_id"}
            for e in TimeEntry.objects.order_by("pk").values()
        ]
        models = (Timesheet, PeriodApproval, PayrollWeek, PayrollAdjustment, PayrollRegister,
                  PayrollRegisterLine)  # fmt: skip
        return entries, [list(m.objects.order_by("pk").values()) for m in models]

    before = frozen()
    moved = list(TimeEntry.objects.filter(project=source).values_list("pk", flat=True))
    assert len(moved) == 15  # two paid weeks of DEV1, DEV2's open week

    client = login_as(org.hr)
    page = client.get(merge_url(source)).content.decode()
    assert "Customer Portal (real)" in page and 'id="merge-plan"' not in page
    preview = client.get(merge_url(source), {"into": target.pk}).content.decode()
    assert "15 entries, 120.00 hours, to I-0457 Customer Portal (real)" in preview
    assert "DEV1 John Kim, DEV2 Sara Ng" in preview and "2026-09-13, 2026-09-20" in preview
    assert "TST Testing" in preview and TimeEntry.objects.filter(project=source).count() == 15

    done = client.post(merge_url(source), {"into": target.pk})
    assert done.url == reverse("admin:projects_project_review")
    assert frozen() == before
    assert set(TimeEntry.objects.filter(project=target).values_list("pk", flat=True)) == set(moved)
    assert {t.code for t in target.tasks.all()} == {"DEV", "TST"}
    source.refresh_from_db()
    assert (source.code, source.active, source.merged_into) == (None, False, target)
    row = AuditLog.objects.get(entity_type="Project", entity_id="I-001")
    assert row.actor == org.hr and row.before == {"code": "I-001", "active": True}
    assert row.after == {**row.after, "merged_into": "I-0457", "code_freed": "I-001",
                         "people": ["DEV1", "DEV2"], "tasks_added": ["TST"]}  # fmt: skip
    assert sorted(row.after["entries"]) == sorted(moved) and row.after["minutes"] == 120 * 60
    tasks_row = AuditLog.objects.get(entity_type="Project", entity_id="I-0457")
    assert tasks_row.after == {"tasks": ["DEV", "TST"], "merged_from": "I-001"}
    target.code = "I-001"  # the freed code can go to the project it really is
    save_project(org.hr, target)

    again = client.post(merge_url(source), {"into": target.pk}).content.decode()
    assert "was already merged into another project" in again
    closed = ProjectFactory(code="I-3592", name="Closed", active=False)
    other = ProjectFactory(code="I-9034", name="Other")
    refusals = (
        (other, "can't be merged into itself"),
        (closed, '"Closed" is closed'),
        (source, "was merged into another project: choose that one"),
    )
    for into, problem in refusals:
        answer = client.post(merge_url(other), {"into": into.pk}).content.decode()
        assert problem in unescape(answer), problem
    assert (
        "Choose the project to merge into."
        in client.get(merge_url(other), {"into": "999999"}).content.decode()
    )
    with pytest.raises(ValidationError, match="closed"):
        merge.merge(org.hr, other, closed)
    assert Project.objects.get(pk=other.pk).active


@pytest.mark.django_db(databases=["default", "payroll"])
def test_an_open_week_saves_to_the_merged_target(org, project, login_as, make_week, fixed_now):
    """T-460: a week still open in someone's browser that saves the merged project — Save
    draft or autosave — saves to the project it was merged into, and on through a project
    merged later, so nobody's typing is lost (D-219)."""
    make_week(org.dev1, WEEK, status="DRAFT", days=1)
    target = ProjectFactory(code="I-0457", name="Real")
    merge.merge(org.hr, project, target)
    client = login_as(org.dev1)
    typed = form(work(WEEK + timedelta(days=2), "09:00", "12:00", project))  # the old project
    assert client.post(reverse("timesheet_week", args=[WEEK]), typed).status_code == 302
    assert set(TimeEntry.objects.values_list("project", flat=True)) == {target.pk}

    final = ProjectFactory(code="I-9999", name="Final")
    merge.merge(org.hr, target, final)
    typed = form(work(WEEK + timedelta(days=3), "09:00", "11:00", project))
    saved = client.post(reverse("timesheet_autosave", args=[WEEK]), typed)
    assert saved.status_code == 200
    assert set(TimeEntry.objects.values_list("project", flat=True)) == {final.pk}
