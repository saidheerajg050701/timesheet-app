"""A project without the company's code shows "Code pending" everywhere — never a made-up
code — and two such projects never get mixed (Change 20, D-220)."""

import csv
import io
from datetime import datetime, time, timedelta
from html import unescape
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.analytics.services.metrics import hours_by_project, load, week_rows
from apps.audit.models import PayView
from apps.audit.services.pay_views import record_view
from apps.directory.services import palette
from apps.notifications.services.changes import row_label
from apps.projects.services.tasks import charge_code, task_problem
from apps.reports.services.project_costs import project_costs
from apps.timesheets.services.weeks import entries_snapshot
from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory, task
from tests.reports.integration.test_project_report import Params, report_for

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))  # fixed_now
WEEK = datetime(2026, 9, 27).date()  # the report's default period at NOW: Sep 27 – Oct 10


@pytest.fixture
def pending(org, project):
    """Two projects without a code, each with a day of DEV1's approved work, and I-001."""
    office = ProjectFactory(code=None, name="Office move")
    fair = ProjectFactory(code=None, name="Fair stand")
    sheet = TimesheetFactory(employee=org.dev1, week_start=WEEK, status="APPROVED")
    for day, booked, minutes in ((1, office, 480), (2, fair, 240), (3, project, 120)):
        TimeEntryFactory(timesheet=sheet, work_date=WEEK + timedelta(days=day), project=booked,
                         task=task("DEV"), start_time=time(9), minutes=minutes,
                         end_time=time(9 + minutes // 60))  # fmt: skip
    return SimpleNamespace(office=office, fair=fair, sheet=sheet)


def test_code_pending_everywhere(org, project, pending, login_as, fixed_now):
    """T-461: "Code pending" in the week grid (label and charge code), Reports → Project hours
    (page, CSV, Excel), project costs, the dashboard's hours by project (two such projects stay
    two lines), the command palette, a week's audit snapshot, the change email's row and the
    rules' messages; report and palette links choose a project by its id, and links saved
    with a code still work (D-220)."""
    office = pending.office
    assert charge_code(office, task("DEV")) == charge_code(office, None) == "Code pending"
    assert charge_code(project, task("DEV")) == "I-001-DEV"
    assert task_problem(office, None) == (
        "project work needs a task — choose one for Office move (Code pending)."
    )

    week = unescape(login_as(org.dev1).get(reverse("timesheet_week", args=[WEEK])).content.decode())
    assert "Office move (Code pending)" in week and 'title="Charge code">Code pending<' in week

    report = report_for(org.hr, hours="all")
    lines = [(p.code_label, p.name, m) for p, m, _ in report.by_project]
    assert lines == [("I-001", "Customer Portal", 120), ("Code pending", "Fair stand", 240),
                     ("Code pending", "Office move", 480)]  # fmt: skip
    assert {"label": "Code pending", "hours": 8.0} in report.chart_data
    client = login_as(org.hr)
    rows = list(csv.reader(io.StringIO(
        client.get(reverse("project_hours_csv")).content.decode("utf-8-sig")
    )))  # fmt: skip
    office_rows = [r for r in rows if r[8] == "Office move"]
    assert office_rows and all(r[7] == r[11] == "Code pending" for r in office_rows)
    book = load_workbook(io.BytesIO(client.get(reverse("project_hours_xlsx")).content))
    by_project = list(book["By project"].iter_rows(min_row=2, values_only=True))
    assert ("Code pending", "Office move", 8.0, 1) in by_project

    costs = project_costs(org.hr, Params({"period": "last"}), NOW)
    assert {(p.project.name, p.label) for p in costs.by_project} >= {
        ("Office move", "Code pending"),
        ("Fair stand", "Code pending"),
    }
    sheets, _ = load(org.dev1, [WEEK])
    totals = hours_by_project(week_rows(org.dev1, [WEEK], sheets, NOW))
    assert totals == [("Code pending", "Office move", 480), ("Code pending", "Fair stand", 240),
                      ("I-001", "Customer Portal", 120)]  # fmt: skip

    (found,) = palette.projects("office")
    assert found.label == "Office move (Code pending)"
    assert found.url == f"{reverse('project_hours')}?project={office.pk}"
    chosen = client.get(reverse("project_hours"), {"project": [office.pk, "i-001", "I-999"]})
    assert chosen.context["report"].filters.projects == [project, office]
    by_id = [str(project.pk), str(office.pk)]
    assert chosen.context["report"].filters.query(False)["project"] == by_id
    assert "Unknown project I-999 — left out." in unescape(chosen.content.decode())
    page = unescape(chosen.content.decode())
    assert f'value="{office.pk}"' in page and "Remove Office move (Code pending)" in page

    snapshot = entries_snapshot(pending.sheet.entries.order_by("work_date"))
    assert snapshot[0]["project"] == "Office move (Code pending)" and snapshot[0]["code_pending"]
    assert "code_pending" not in snapshot[2] and snapshot[2]["project"] == "I-001"
    assert row_label(snapshot[0]) == "Office move (Code pending) · DEV"
    assert row_label(snapshot[2]) == "I-001-DEV"

    record_view(org.hr, PayView.What.EMPLOYEE, employee=org.dev1, projects=[project, office])
    assert PayView.objects.get().projects == "I-001, Office move (Code pending)"
