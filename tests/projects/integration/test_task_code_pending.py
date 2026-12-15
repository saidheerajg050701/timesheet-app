"""A task without the company's code shows "Code pending" everywhere — never a made-up code —
and two such tasks never get mixed: the app knows a task by its id (Change 21, D-226)."""

import csv
import io
from datetime import date, datetime, time, timedelta
from html import unescape
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from openpyxl import load_workbook

from apps.analytics.services.metrics import hours_by_task, load, task_chart, week_rows
from apps.notifications.services.changes import row_label
from apps.projects.models import Task
from apps.projects.services.tasks import charge_code, row_name
from apps.reports.services.project_costs import project_costs
from apps.timesheets.models import TimeEntry
from apps.timesheets.services.validation import validate_entries
from apps.timesheets.services.weeks import entries_snapshot
from tests.factories import ProjectFactory, TimeEntryFactory, TimesheetFactory, task
from tests.forms import form, work
from tests.reports.integration.test_project_report import Params, report_for

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))  # fixed_now
WEEK = date(2026, 9, 27)  # the report's default period at NOW: Sep 27 – Oct 10
OPEN = date(2026, 10, 18)  # the open week at NOW


@pytest.fixture
def pending(org, project):
    """Two tasks without a code on I-001, a day of DEV1's approved work on each, one DEV day
    and one day saved before tasks existed."""
    migration = Task.objects.create(name="Data migration", sort_order=100, standard=False)
    move = Task.objects.create(name="Office move", sort_order=110, standard=False)
    project.tasks.add(migration, move)
    sheet = TimesheetFactory(employee=org.dev1, week_start=WEEK, status="APPROVED")
    for day, booked, minutes in ((1, migration, 480), (2, move, 240), (3, task("DEV"), 120),
                                 (4, None, 60)):  # fmt: skip
        TimeEntryFactory(timesheet=sheet, work_date=WEEK + timedelta(days=day), project=project,
                         task=booked, start_time=time(9), minutes=minutes,
                         end_time=time(9 + minutes // 60, minutes % 60))  # fmt: skip
    return SimpleNamespace(migration=migration, move=move, sheet=sheet)


def test_code_pending_tasks_everywhere(org, project, pending, login_as, fixed_now):
    """T-475: a task without a code is "Code pending" — and two such tasks stay two — in the
    week grid (rows, cells, charge code), the rules' messages (named by project and task, also
    for a Code pending project), Reports → Project hours (page, CSV, Excel), project costs, the
    dashboard's hours by task, a week's audit snapshot and the change email's rows; "Task not
    recorded" stays its own line; a week page drawn before this change, which posts a task's
    code, still saves (D-226, D-220)."""
    migration, move = pending.migration, pending.move
    assert charge_code(project, migration) == charge_code(project, move) == "Code pending"
    assert row_name(project, migration) == "I-001 · Data migration (Code pending)"
    office = ProjectFactory(code=None, name="Office")
    assert row_name(office, task("DEV")) == "Office (Code pending) · DEV"
    assert row_name(project, task("DEV")) == "I-001-DEV"

    grid = login_as(org.dev1).get(reverse("timesheet_week", args=[WEEK]))
    labels = [(r.label, r.charge_code) for r in grid.context["grid"].rows]
    assert labels == [
        ("I-001 Customer Portal · Task not recorded", "I-001"),  # history first, as before
        ("I-001 Customer Portal · DEV Development", "I-001-DEV"),
        ("I-001 Customer Portal · Data migration (Code pending)", "Code pending"),
        ("I-001 Customer Portal · Office move (Code pending)", "Code pending"),
    ]
    keys = [r.key for r in grid.context["grid"].rows]
    assert f"PROJECT:{project.pk}:{migration.pk}" in keys and len(set(keys)) == len(keys) == 4
    html = unescape(grid.content.decode())
    assert f'id="cell-project-{project.pk}-{move.pk}-{(WEEK + timedelta(days=2)).isoformat()}"' in (
        html
    )

    day = OPEN + timedelta(days=1)
    clash = [
        SimpleNamespace(**e)
        for e in (
            {"category": "PROJECT", "project": project, "task": migration, "work_date": day,
             "start_time": time(9), "end_time": time(12), "minutes": 180, "reason": ""},
            {"category": "PROJECT", "project": project, "task": move, "work_date": day,
             "start_time": time(11), "end_time": time(13), "minutes": 120, "reason": ""},
        )
    ]  # fmt: skip
    (message,) = [m for m in validate_entries(org.dev1, OPEN, clash) if "overlap" in m]
    assert "I-001 · Data migration (Code pending)" in message
    assert "I-001 · Office move (Code pending)" in message

    report = report_for(org.hr, hours="all")
    assert report.by_task[-3:] == [
        ("Code pending", "Data migration", 480),
        ("Code pending", "Office move", 240),
        ("", "Task not recorded", 60),
    ]
    client = login_as(org.hr)
    page = unescape(client.get(reverse("project_hours"), {"hours": "all"}).content.decode())
    assert ">Data migration (Code pending)<" in page and ">Office move (Code pending)<" in page
    rows = list(csv.reader(io.StringIO(
        client.get(reverse("project_hours_csv")).content.decode("utf-8-sig")
    )))  # fmt: skip
    mine = {r[10]: (r[9], r[11]) for r in rows[1:] if r[8] == "Customer Portal"}
    assert mine["Data migration"] == mine["Office move"] == ("Code pending", "Code pending")
    book = load_workbook(io.BytesIO(client.get(reverse("project_hours_xlsx")).content))
    headings = next(book["By employee"].iter_rows(max_row=1, values_only=True))
    assert {"Data migration (Code pending)", "Office move (Code pending)"} <= set(headings)
    by_task = list(book["By task"].iter_rows(min_row=2, values_only=True))
    assert ("Code pending", "Data migration", 8.0) in by_task
    assert ("Code pending", "Office move", 4.0) in by_task

    costs = project_costs(org.hr, Params({"period": "last"}), NOW)
    lines = [line.label for line in costs.by_task]
    assert "Data migration (Code pending)" in lines and "Office move (Code pending)" in lines
    sheets, _ = load(org.dev1, [WEEK])
    tasks = hours_by_task(week_rows(org.dev1, [WEEK], sheets, NOW))
    assert tasks == [
        ("Code pending", "Data migration", 480),
        ("Code pending", "Office move", 240),
        ("DEV", "Development", 120),
        ("", "Task not recorded", 60),
    ]
    assert [c["label"] for c in task_chart(tasks)] == [
        "Data migration (Code pending)",
        "Office move (Code pending)",
        "DEV",
        "Task not recorded",
    ]

    snapshot = entries_snapshot(pending.sheet.entries.order_by("work_date"))
    assert snapshot[0]["task"] == "Data migration (Code pending)"
    assert snapshot[0]["task_code_pending"] and "task_code_pending" not in snapshot[2]
    assert row_label(snapshot[0]) == "I-001 · Data migration (Code pending)"
    assert row_label(snapshot[2]) == "I-001-DEV"

    before = form(work(OPEN + timedelta(days=1), "09:00", "12:00", project))
    before["entry-0-task"] = "tst"  # a page drawn before Change 21 posts the code
    before["grid-row"] = [f"PROJECT:{project.pk}:TST"]
    dev1 = login_as(org.dev1)
    assert dev1.post(reverse("timesheet_week", args=[OPEN]), before).status_code == 302
    assert TimeEntry.objects.get(timesheet__week_start=OPEN).task == task("TST")
    before["entry-0-start"] = "9am"  # a failed save shows the row again, keyed by the id
    failed = dev1.post(reverse("timesheet_week", args=[OPEN]), before)
    assert [r.key for r in failed.context["grid"].rows] == [
        f"PROJECT:{project.pk}:{task('TST').pk}"
    ]
