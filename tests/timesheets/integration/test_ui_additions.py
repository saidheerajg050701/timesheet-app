"""The small additions of Change 14 (D-177): today's column and the week tiles, the Approvals
count tiles and filter tabs, and the Dashboard's "Waiting for you" tile. The clock is
fixed_now: Wednesday 2026-10-21 10:00 company time."""

import re
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse

from apps.timesheets.services.approvals import approve_period, list_summary, period_rows
from apps.timesheets.services.changes import raise_request
from apps.timesheets.services.pending import waiting_for
from tests.factories import EmployeeFactory
from tests.forms import brk, form, leave, work

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])  # approving publishes

TZ = ZoneInfo("America/Chicago")
THIS_WEEK = date(2026, 10, 18)  # Sun Oct 18 – Sat Oct 24: today is its Wednesday
LAST_WEEK = date(2026, 10, 11)
PERIOD = date(2026, 9, 27)  # the last finished pay period: Sep 27 + Oct 4; approve by Oct 12
WEEK2 = PERIOD + timedelta(weeks=1)
OLDER = PERIOD - timedelta(weeks=2)  # Sep 13 + Sep 20
CURRENT = date(2026, 10, 11)  # the pay period in progress


def tile(html, tile_id):
    """The value shown on a stat tile."""
    part = html.split(f'id="{tile_id}"')[1]
    return re.search(r'data-role="tile-value">([^<]*)<', part).group(1)


def test_today_column_and_week_tiles(org, project, make_week, login_as, fixed_now):
    """T-301: the weekly grid marks today's column (company time, only in the current week) and
    shows four tiles under it — Hours worked, Leave, Break (unpaid), Status — with the same
    numbers as the Day summary's Week column; they follow the rows as typed, and a row action
    keeps today's column (D-177)."""
    monday, tuesday = THIS_WEEK + timedelta(days=1), THIS_WEEK + timedelta(days=2)
    rows = form(
        work(monday, "09:00", "12:00", project),
        brk(monday, "12:00", "12:30"),
        work(monday, "12:30", "17:00", project),
        leave(tuesday, "4"),
    )
    client = login_as(org.dev1)
    url = reverse("timesheet_week", args=[THIS_WEEK])
    html = client.post(url, rows, follow=True).content.decode()
    assert 'data-today="3"' in html  # Sunday is column 0: Wednesday is 3
    today_head = html.split("is-today")[1].split("</th>")[0]
    assert "Wed" in today_head and '<span class="grid-today-mark">Today</span>' in today_head
    assert html.count("grid-today-mark") == 1

    summary = html.split('id="day-summary"')[1]
    for tile_id, cell_id, value in (
        ("tile-worked", "week-worked", "7:30"),
        ("tile-leave", "week-leave", "4:00"),
        ("tile-break", "week-break", "0:30"),
    ):
        assert tile(html, tile_id) == value
        assert f'id="{cell_id}">{value}<' in summary  # the Day summary says the same
    assert tile(html, "tile-status") == "Draft" and "of 40:00 expected" in summary
    assert html.index('id="entries"') < html.index('id="week-tiles"') < html.index("Day summary")

    typed = form(work(monday, "09:00", "11:00", project))  # not saved: the tiles follow
    live = client.post(reverse("timesheet_totals", args=[THIS_WEEK]), typed).content.decode()
    assert tile(live, "tile-worked") == "2:00" and tile(live, "tile-status") == "Draft"
    key = f"PROJECT:{project.pk}:DEV"
    grid = client.post(
        reverse("timesheet_rows", args=[THIS_WEEK]),
        {**rows, "grid-row": key, "row-action": "delete", "row-key": key},
    )
    assert grid.status_code == 200 and 'data-today="3"' in grid.content.decode()

    make_week(org.dev1, LAST_WEEK)
    past = client.get(reverse("timesheet_week", args=[LAST_WEEK])).content.decode()
    assert "data-today" not in past and "grid-today-mark" not in past
    assert tile(past, "tile-worked") == "40:00" and tile(past, "tile-status") == "Submitted"
    approvals = login_as(org.manager).get(reverse("approval_detail", args=[CURRENT, "DEV1"]))
    assert "data-today" not in approvals.content.decode()  # only on the employee's own grid


@pytest.fixture
def mixed_team(org, make_week, fixed_now):
    """Priya's list for Sep 27 – Oct 10: John clean with overtime, Sara locked (nothing
    entered), Ann waiting on a change request, Ben already approved, Cy reopened."""
    ann, ben, cy = (
        EmployeeFactory(employee_code=code, first_name=first, last_name="Zed", manager=org.manager)
        for code, first in (("ANN", "Ann"), ("BEN", "Ben"), ("CY", "Cy"))
    )
    make_week(org.dev1, PERIOD, end=time(18))  # 45 h: overtime
    make_week(org.dev1, WEEK2)
    for person in (ann, ben):
        make_week(person, PERIOD)
        make_week(person, WEEK2)
    raise_request(ann, WEEK2, "Friday is wrong", now=fixed_now)
    approve_period(org.manager, ben, PERIOD, now=fixed_now)
    make_week(cy, PERIOD)
    make_week(cy, WEEK2, "REOPENED", reopen_until=fixed_now + timedelta(hours=5))
    return {"ann": ann, "ben": ben, "cy": cy}


def test_approvals_count_tiles_and_filter_tags(org, mixed_team, login_as, fixed_now):
    """T-302: the Approvals page counts Team members, Ready to approve (can be decided now, no
    locked week), Locked and Overdue (not approved after the approval deadline) and tags every
    row for the tabs All / Ready / Locked / Change requested / Overtime — from the rows it
    already shows; Approve, Reject and Bulk approve rules are untouched (D-177)."""
    rows = period_rows(org.manager, PERIOD, fixed_now)
    tags = {row.employee.employee_code: row.filters for row in rows}
    assert tags == {
        "DEV1": ["ready", "overtime"],
        "DEV2": ["locked"],
        "ANN": ["change"],  # an open change request blocks the decision: not ready
        "BEN": [],  # approved: nothing left to do
        "CY": [],  # reopened: waiting for the employee
    }
    summary = list_summary(rows, overdue=True)
    assert (summary.team, summary.ready, summary.locked, summary.overdue) == (5, 1, 1, 4)
    assert summary.tabs == [
        ("all", "All", 5),
        ("ready", "Ready", 1),
        ("locked", "Locked", 1),
        ("change", "Change requested", 1),
        ("overtime", "Overtime", 1),
    ]
    assert list_summary(rows, overdue=False).overdue == 0
    assert list_summary([], overdue=True).tabs[0] == ("all", "All", 0)
    by_code = {row.employee.employee_code: row for row in rows}
    assert by_code["DEV1"].can_decide and not by_code["DEV1"].can_bulk  # overtime: no bulk
    assert not by_code["ANN"].can_decide and by_code["DEV2"].can_decide  # as before (D-139)

    html = login_as(org.manager).get(reverse("approvals"), {"period": PERIOD}).content.decode()
    values = [tile(html, f"tile-{name}") for name in ("team", "ready", "locked", "overdue")]
    assert values == ["5", "1", "1", "4"]
    tabs = re.findall(
        r'data-filter="(\w+)" aria-pressed="(\w+)">([^<]+) <span class="filter-tab-count">(\d+)<',
        html,
    )
    assert tabs == [
        ("all", "true", "All", "5"),
        ("ready", "false", "Ready", "1"),
        ("locked", "false", "Locked", "1"),
        ("change", "false", "Change requested", "1"),
        ("overtime", "false", "Overtime", "1"),
    ]
    shown = dict(re.findall(r'<tr data-employee="(\w+)" data-filters="([^"]*)"', html))
    assert shown == {code: " ".join(found) for code, found in tags.items()}
    assert 'id="filter-empty" hidden' in html and "timesheets/approvals.js" in html

    current = login_as(org.manager).get(reverse("approvals"), {"period": CURRENT}).content.decode()
    assert tile(current, "tile-overdue") == "0"  # its deadline hasn't come yet
    assert login_as(org.dev1).get(reverse("approvals")).status_code == 403


def test_waiting_for_you(org, mixed_team, make_week, login_as, fixed_now):
    """T-303: the Dashboard's "Waiting for you" tile, for people who approve others only:
    everyone they approve who isn't approved yet in a finished pay period — every period the
    Approvals list offers, from the first one the app has data for, never the period in
    progress — and their open change requests, with links to both pages (D-177)."""
    waiting = waiting_for(org.manager, fixed_now)
    assert (waiting.approvals, waiting.periods, waiting.oldest) == (4, 1, PERIOD)
    assert waiting.requests == 1

    make_week(org.dev1, OLDER)  # an older period now has data: its people wait too
    make_week(org.dev1, OLDER + timedelta(weeks=1))
    waiting = waiting_for(org.manager, fixed_now)
    assert (waiting.approvals, waiting.periods, waiting.oldest) == (9, 2, OLDER)
    approve_period(org.manager, org.dev1, OLDER, now=fixed_now)
    approve_period(org.manager, org.dev1, PERIOD, now=fixed_now)
    assert waiting_for(org.manager, fixed_now).approvals == 7
    make_week(org.dev2, CURRENT)  # the period in progress never counts
    assert waiting_for(org.manager, fixed_now).approvals == 7

    html = login_as(org.manager).get(reverse("home")).content.decode()
    assert tile(html, "waiting-approvals") == "7" and tile(html, "waiting-requests") == "1"
    box = html.split('id="waiting-for-you"')[1].split("</section>")[0]
    assert f'href="{reverse("approvals")}?period={OLDER.isoformat()}"' in box
    assert f'href="{reverse("request_inbox")}"' in box
    assert "7 to approve in 2 finished pay periods" in box

    assert 'id="waiting-for-you"' not in login_as(org.dev1).get(reverse("home")).content.decode()
    hr = waiting_for(org.hr, fixed_now)  # an admin approves people with no manager: the CEO
    assert (hr.approvals, hr.periods, hr.requests) == (2, 2, 0)
    assert 'id="waiting-for-you"' in login_as(org.hr).get(reverse("home")).content.decode()


def test_nothing_waits_before_the_app_has_data(org, login_as, fixed_now):
    """T-304: with no timesheet or approval anywhere, no period counts as waiting; the tile
    says everyone is approved and links to Approvals (D-177)."""
    waiting = waiting_for(org.manager, datetime(2026, 10, 21, 10, 0, tzinfo=TZ))
    assert (waiting.approvals, waiting.periods, waiting.oldest, waiting.requests) == (0, 0, None, 0)
    html = login_as(org.manager).get(reverse("home")).content.decode()
    box = html.split('id="waiting-for-you"')[1].split("</section>")[0]
    assert "everyone is approved" in box and "none open" in box
    assert f'href="{reverse("approvals")}"' in box
