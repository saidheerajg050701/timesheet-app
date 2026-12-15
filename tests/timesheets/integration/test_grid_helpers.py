"""Copy last week's rows and Fill across (Change 15, D-183, D-184): both only rewrite the week
as typed, like the other row actions (D-129); nothing is saved until the week is saved. The
clock is fixed_now: Wednesday 2026-10-21 10:00, in the week of Sunday Oct 18."""

import re
from datetime import date, time, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.timesheets.forms import parse_entries, parse_grid_keys
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services.grid_rows import copy_last_week, fill_across, rows_from_week
from tests.factories import (
    ProjectFactory,
    TimeEntryFactory,
    TimesheetFactory,
    row_key,
    task_value,
)
from tests.forms import brk, form, leave, work

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

WEEK = date(2026, 10, 18)
SUN, MON, TUE, WED, THU, FRI, SAT = (WEEK + timedelta(days=n) for n in range(7))
LAST_WEEK = date(2026, 10, 11)


def rows_url(week=WEEK):
    return reverse("timesheet_rows", args=[week])


def row_keys(html):
    return re.findall(r'<tr class="grid-row[^"]*" data-row-key="([^"]*)"', html)


def notice(html):
    return re.search(r'data-role="grid-notice" role="status" data-notice="([^"]*)"', html).group(1)


def day_hours(html, key):
    """The seven day cells of one grid row, as shown ("" = empty)."""
    row = html.split(f'data-row-key="{key}"')[1].split("</tr>")[0]
    return re.findall(r'data-role="cell-hours">([^<]*)<', row)


def last_week(employee, project, other):
    """Last week: project work, a meeting, a break, PTO, and work on another project."""
    sheet = TimesheetFactory(employee=employee, week_start=LAST_WEEK, status="SUBMITTED")
    monday = LAST_WEEK + timedelta(days=1)
    TimeEntryFactory(timesheet=sheet, work_date=monday, project=project)
    TimeEntryFactory(timesheet=sheet, work_date=monday + timedelta(days=1), project=other)
    for category, start, end in (("MEETING", 17, 18), ("BREAK", 18, 19)):
        TimeEntryFactory(
            timesheet=sheet, work_date=monday, category=category, project=None, task=None,
            start_time=time(start), end_time=time(end), minutes=60,
        )  # fmt: skip
    TimeEntryFactory(
        timesheet=sheet, work_date=monday + timedelta(days=3), category="PTO", project=None,
        task=None, start_time=None, end_time=None, minutes=480,
    )  # fmt: skip
    return sheet


def test_copy_last_weeks_rows(org, project, login_as, fixed_now):
    """T-328: "Copy last week's rows" adds last week's rows — project + task and categories —
    to a week that has no rows, without any hours; a project that is no longer active is left
    out and named; nothing is saved; it is offered only on the employee's own editable week
    while it has no rows and last week has some, refused once the week has rows, and not
    available in a manager's edit (D-183)."""
    other = ProjectFactory(code="I-002", name="Mobile App")
    last_week(org.dev1, project, other)
    portal, mobile = row_key(project), row_key(other)
    rows, left_out = rows_from_week(org.dev1, WEEK)
    assert [":".join(key).rstrip(":") + (":" if not key[1] else "") for key in rows] == [
        portal, "MEETING:", "BREAK:", mobile, "PTO:",
    ]  # fmt: skip
    assert left_out == [] and rows_from_week(org.dev2, WEEK) == ([], [])

    client = login_as(org.dev1)
    page = client.get(reverse("timesheet_week", args=[WEEK])).content.decode()
    assert 'data-grid-action="copy-last-week"' in page and row_keys(page) == []

    other.active = False  # closed since last week
    other.save()
    html = client.post(rows_url(), {"row-action": "copy"}).content.decode()
    assert sorted(row_keys(html)) == sorted([portal, "MEETING:", "BREAK:", "PTO:"])
    for key in (portal, "MEETING:", "BREAK:", "PTO:"):
        assert day_hours(html, key) == [""] * 7  # rows only: never hours
    assert notice(html) == (
        "Added 4 rows from last week. Click a day to enter this week&#x27;s time. Left out, "
        "because it can&#x27;t be booked any more: I-002 Mobile App · DEV Development."
    )
    assert 'data-grid-action="copy-last-week"' not in html  # the week has rows now
    assert not Timesheet.objects.filter(week_start=WEEK).exists()  # nothing was saved
    assert TimeEntry.objects.filter(timesheet__week_start=WEEK).count() == 0

    refused = client.post(rows_url(), {"row-action": "copy", "grid-row": ["MEETING:"]})
    assert refused.status_code == 400
    assert refused.content.decode() == "Copy last week's rows is for a week that has no rows yet."
    with pytest.raises(ValidationError, match="no rows to copy"):
        copy_last_week([], [], org.dev2, WEEK)

    saved = client.post(  # a week with a saved row: not offered
        reverse("timesheet_week", args=[WEEK]), form(work(MON, "09:00", "10:00", project))
    )
    assert saved.status_code == 302
    page = client.get(reverse("timesheet_week", args=[WEEK])).content.decode()
    assert 'data-grid-action="copy-last-week"' not in page
    read_only = client.get(reverse("timesheet_week", args=[LAST_WEEK])).content.decode()
    assert 'data-grid-action="copy-last-week"' not in read_only

    manager = login_as(org.manager)  # a manager's edit has no "copy last week"
    period = date(2026, 9, 27)
    edit = reverse("approval_week_edit", args=[period, "DEV2", period])
    assert 'data-grid-action="copy-last-week"' not in manager.get(edit).content.decode()
    refused = manager.post(
        reverse("approval_week_rows", args=[period, "DEV2", period]), {"row-action": "copy"}
    )
    assert refused.status_code == 400


def fill(employee, day, *rows, source):
    """fill_across on the rows as a browser would post them."""
    post = form(*rows)
    from django.http import QueryDict

    data = QueryDict(mutable=True)
    for key, value in post.items():
        data[key] = value
    parsed = parse_entries(data, WEEK)
    result = fill_across(
        parsed.rows, parsed.entries, parse_grid_keys(data), source, day.isoformat(), employee, WEEK
    )
    return result, parsed


def test_fill_across_rules(org, project, fixed_now):
    """T-329: Fill across copies one day's slots of a row — times, hours and reasons — to the
    week's other weekdays, Monday to Friday only, as typed. A day is skipped when the row
    already has time there, when the copy would overlap other time that day, push the day
    over 24 hours, or fall on a day the person isn't employed (validate_entries decides); it
    needs time on the source day, and a day whose time can't be read is refused (D-184)."""
    key = ("PROJECT", str(project.pk), task_value("DEV"))
    morning = work(MON, "09:00", "12:00", project, reason="Build")
    afternoon = work(MON, "13:00", "17:00", project, reason="Review")
    result, parsed = fill(
        org.dev1, MON,
        morning, afternoon,
        work(TUE, "08:00", "09:00", project),  # the row already has time on Tuesday
        work(WED, "11:00", "14:00", category="MEETING"),  # would overlap on Wednesday
        brk(THU, "12:00", "13:00"),  # fits between the two slots on Thursday
        source=key,
    )  # fmt: skip
    assert [f"{day:%a}" for day in result.filled] == ["Thu", "Fri"] and result.slots == 4
    assert [(f"{day:%a}", why) for day, why in result.skipped] == [
        ("Tue", "this row already has time"),
        ("Wed", "it would overlap other time that day"),
    ]
    copies = [(r.work_date, r.start, r.end, r.reason) for r in parsed.rows if r.index >= 5]
    assert copies == [
        (THU.isoformat(), "09:00", "12:00", "Build"),
        (THU.isoformat(), "13:00", "17:00", "Review"),
        (FRI.isoformat(), "09:00", "12:00", "Build"),
        (FRI.isoformat(), "13:00", "17:00", "Review"),
    ]
    assert len({r.index for r in parsed.rows}) == len(parsed.rows)  # every slot its own number
    assert not {r.work_date for r in parsed.rows} & {SUN.isoformat(), SAT.isoformat()}

    result, parsed = fill(org.dev1, SAT, work(SAT, "10:00", "12:00", project), source=key)
    assert [f"{day:%a}" for day in result.filled] == ["Mon", "Tue", "Wed", "Thu", "Fri"]

    result, parsed = fill(  # leave is hours; a day can't go over 24 hours
        org.dev1, MON,
        leave(MON, "8"), work(TUE, "00:00", "23:45", project), source=("PTO", "", ""),
    )  # fmt: skip
    assert [f"{day:%a}" for day in result.filled] == ["Wed", "Thu", "Fri"]
    assert result.skipped[0][1] == "the day would have more than 24 hours"
    assert {r.hours for r in parsed.rows if r.category == "PTO"} == {"8"}

    org.dev2.end_date = WED  # leaves on Wednesday: Thursday and Friday can't be filled
    org.dev2.save()
    result, _ = fill(org.dev2, MON, morning, source=key)
    assert [f"{day:%a}" for day in result.filled] == ["Tue", "Wed"]
    assert {why for _, why in result.skipped} == {"after the last working day"}  # D-213

    with pytest.raises(ValidationError, match="Enter this day's time first"):
        fill(org.dev1, TUE, morning, source=key)
    with pytest.raises(ValidationError, match="Fix this day's time first"):
        fill(org.dev1, MON, work(MON, "25:99", "soon", project), source=key)
    result, _ = fill(org.dev1, MON, work(MON, "12:00", "09:00", project), source=key)
    assert result.filled == []  # an end before its start breaks a rule on every day it goes to
    assert {why for _, why in result.skipped} == {"it would break a rule that day"}
    with pytest.raises(ValidationError, match="Choose a day of this week"):
        fill(org.dev1, WEEK + timedelta(days=9), morning, source=key)


def test_fill_across_in_the_week_editors(org, project, make_week, login_as, fixed_now):
    """T-330: the "fill" row action re-draws the grid with the day's time copied and says
    which days were filled and skipped; nothing is saved by it — saving applies every rule as
    always; it works the same in a manager's edit, for the employee whose week it is, and is
    refused on a week that can't be changed (D-184)."""
    key = row_key(project)
    rows = form(
        work(MON, "09:00", "17:00", project), work(WED, "10:00", "11:00", category="MEETING")
    )
    client = login_as(org.dev1)
    page = client.get(reverse("timesheet_week", args=[WEEK])).content.decode()
    assert page.count('data-grid-action="fill-across"') == 0  # no rows yet
    html = client.post(
        rows_url(), {**rows, "grid-row": [key, "MEETING:"], "row-action": "fill", "row-key": key,
                     "fill-day": MON.isoformat()},
    ).content.decode()  # fmt: skip
    assert day_hours(html, key) == ["", "8.00", "8.00", "", "8.00", "8.00", ""]
    assert notice(html) == (
        "Copied to Tue, Thu and Fri. Skipped Wed (it would overlap other time that day). "
        "Save to keep this change."
    )
    assert html.count('data-grid-action="fill-across"') == 14  # every day box of both rows
    assert TimeEntry.objects.count() == 0  # as typed only

    nothing = client.post(
        rows_url(), {**rows, "grid-row": [key], "row-action": "fill", "row-key": key,
                     "fill-day": TUE.isoformat()},
    )  # fmt: skip
    assert nothing.status_code == 400
    assert "Enter this day's time first" in nothing.content.decode()

    make_week(org.dev1, LAST_WEEK)  # submitted: can't be changed
    locked = client.post(rows_url(LAST_WEEK), {"row-action": "fill", "row-key": key})
    assert locked.status_code == 403

    period = date(2026, 9, 27)
    monday = period + timedelta(days=1)
    org.dev2.end_date = monday + timedelta(days=2)  # Sara's last day: that Wednesday
    org.dev2.save()
    manager = login_as(org.manager)
    edited = manager.post(
        reverse("approval_week_rows", args=[period, "DEV2", period]),
        {**form(work(monday, "09:00", "17:00", project)), "grid-row": [key], "row-action": "fill",
         "row-key": key, "fill-day": monday.isoformat()},
    )  # fmt: skip
    html = edited.content.decode()
    assert day_hours(html, key) == ["", "8.00", "8.00", "8.00", "", "", ""]  # Sara's employment
    assert "Skipped Thu (after the last working day); Fri (after the last working day)." in (
        notice(html)
    )  # D-213
    assert TimeEntry.objects.filter(timesheet__employee=org.dev2).count() == 0
