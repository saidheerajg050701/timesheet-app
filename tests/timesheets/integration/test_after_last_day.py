"""Hours after a person's last working day are kept but count nowhere (Change 18, D-213)."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.analytics.services.metrics import hours_by_project, load, week_rows
from apps.audit.models import AuditLog
from apps.directory.services import directory_admin
from apps.payroll.models import PayrollAdjustment, PayrollRegisterLine, PayrollWeek
from apps.payroll.services.export import export_period, mark_paid
from apps.payroll.services.sync import sync_payroll_counts
from apps.timesheets.models import TimeEntry
from apps.timesheets.services.approvals import period_rows
from apps.timesheets.services.summary import summarize
from apps.timesheets.services.validation import EntryData
from apps.timesheets.services.weeks import my_weeks, save_week
from tests.factories import TimeEntryFactory, TimesheetFactory, task
from tests.payroll.integration.test_adjustments import payroll  # noqa: F401 — the fixture
from tests.reports.integration.test_project_report import report_for

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

TZ = ZoneInfo("America/Chicago")
NOW = datetime(2026, 10, 21, 10, 0, tzinfo=TZ)  # fixed_now
PAID = date(2026, 9, 13)  # weeks Sep 13 + Sep 20
LAST = date(2026, 9, 27)  # weeks Sep 27 + Oct 4: the report's default period at NOW
DAY = 480  # 09:00–17:00


def end_employment(actor, person, day, capture):
    """Admin → Deactivate, with the after-commit payroll step run."""
    with capture(execute=True):
        directory_admin.deactivate(actor, [person], day)


def test_hours_after_the_last_day_count_nowhere(org, make_week, django_capture_on_commit_callbacks):
    """T-438: Admin → Deactivate takes an end date before the person's last hours (no longer
    refused); the hours after it stay saved and count nowhere: not in the week's totals, the
    list of weeks, the approvals' totals, Reports → Project hours or the dashboard; the same
    rule in the database and in Python (D-213)."""
    for week in (LAST, LAST + timedelta(weeks=1)):
        make_week(org.dev2, week)  # 40 h each, Mon–Fri
    tuesday = LAST + timedelta(days=2)
    end_employment(org.hr, org.dev2, tuesday, django_capture_on_commit_callbacks)
    org.dev2.refresh_from_db()
    assert (org.dev2.status, org.dev2.end_date) == ("INACTIVE", tuesday)
    assert TimeEntry.objects.filter(timesheet__employee=org.dev2).count() == 10  # all kept
    counted = TimeEntry.objects.filter(timesheet__employee=org.dev2).counted()
    assert counted.count() == 2 and all(e.work_date <= tuesday for e in counted)
    after = TimeEntry.objects.filter(timesheet__employee=org.dev2).after_last_day()
    assert after.count() == 8

    sheet = org.dev2.timesheets.get(week_start=LAST)
    summary = summarize(list(sheet.entries.all()), org.dev2, LAST)
    assert (summary.worked, summary.uncounted) == (2 * DAY, 3 * DAY)
    assert [d.after_last_day for d in summary.days] == [False] * 3 + [True] * 4
    weeks = {state.week_start: worked for state, worked, _ in my_weeks(org.dev2, NOW, count=4)}
    assert weeks[LAST] == 2 * DAY and weeks[LAST + timedelta(weeks=1)] == 0  # kept, not counted
    (row,) = [r for r in period_rows(org.manager, LAST, NOW) if r.employee == org.dev2]
    assert row.worked == 2 * DAY
    assert [w.required for w in row.weeks] == [True, False]  # wholly after the last day
    report = report_for(org.hr, hours="all")  # submitted, not yet approved
    dev2 = next(p for p in report.people if p.employee == org.dev2)
    assert dev2.total == 2 * DAY
    starts = [LAST, LAST + timedelta(weeks=1)]
    sheets, _ = load(org.dev2, starts)
    projects = hours_by_project(week_rows(org.dev2, starts, sheets, NOW))
    assert sum(minutes for _, _, minutes in projects) == 2 * DAY


def test_a_save_keeps_the_hours_after_the_last_day(org, project, login_as, fixed_now):
    """T-439: the week page marks the days after the last working day, makes them read-only and
    leaves them out of every total; a save — Save draft or autosave — keeps their hours exactly
    as saved, and refuses a change there with a plain message (D-213)."""
    week = date(2026, 10, 18)
    monday, tuesday = week + timedelta(days=1), week + timedelta(days=2)
    sheet = TimesheetFactory(employee=org.dev1, week_start=week, status="DRAFT", submitted_at=None)
    for day in (monday, tuesday):
        TimeEntryFactory(timesheet=sheet, work_date=day, project=project, minutes=DAY)
    org.dev1.end_date = monday  # e.g. from a file: the person leaves today or later
    org.dev1.save()

    page = login_as(org.dev1).get(reverse("timesheet_week", args=[week])).content.decode()
    assert page.count("After last working day") == 5  # Tue – Sat
    assert "data-uncounted" in page and page.count(" disabled>") >= 1
    assert 'data-role="week-total">8.00<' in page  # Monday only

    reason = sheet.entries.get(work_date=tuesday).reason

    def typed(minutes_tuesday):
        return [
            EntryData(monday, "PROJECT", project, 300, reason, time(9), time(14), task("DEV")),
            EntryData(tuesday, "PROJECT", project, minutes_tuesday, reason, time(9),
                      time(9 + minutes_tuesday // 60), task("DEV")),
        ]  # fmt: skip

    save_week(org.dev1, week, typed(DAY), now=fixed_now)
    entries = {e.work_date: e.minutes for e in sheet.entries.all()}
    assert entries == {monday: 300, tuesday: DAY}  # Monday changed, Tuesday kept as it was
    with pytest.raises(ValidationError, match="after the last working day .* can't be added"):
        save_week(org.dev1, week, typed(240), now=fixed_now, autosave=True)
    with pytest.raises(ValidationError, match="can't be added or changed"):
        save_week(org.dev1, week, typed(DAY)[:1], now=fixed_now)  # Tuesday left out
    assert {e.work_date: e.minutes for e in sheet.entries.all()} == entries


def test_payroll_follows_the_last_working_day(
    org,
    payroll,  # noqa: F811
    django_capture_on_commit_callbacks,
):
    """T-440: an end date set after the weeks were approved, exported and paid: the weeks get a
    new version with only the hours up to the last working day, and the difference is an
    adjustment in the next open register — the paid register and its lines are never edited;
    the audit log names the days and hours; reactivating makes them count again, with another
    adjustment; the repair (sync_payroll) finds nothing more to do (D-213, D-118–D-121)."""
    payroll.approved(org.dev1, PAID)
    batch = export_period(PAID, system_actor="test", at=NOW)
    mark_paid(batch, system_actor="test", at=NOW)
    lines = list(PayrollRegisterLine.objects.values())
    wednesday = PAID + timedelta(days=3)
    capture = django_capture_on_commit_callbacks

    end_employment(org.hr, org.dev1, wednesday, capture)

    row = AuditLog.objects.get(entity_type="HoursAfterLastDay")
    assert row.after["counted"] is False and row.after["minutes"] == 7 * DAY
    assert row.after["days"][0] == "2026-09-17" and row.actor == org.hr
    first, second = (
        PayrollWeek.objects.filter(employee_code="DEV1", week_start=w)
        .exclude(status="SUPERSEDED")
        .get()
        for w in (PAID, PAID + timedelta(weeks=1))
    )
    assert (first.version, first.total_minutes) == (2, 3 * DAY)
    assert (second.version, second.total_minutes) == (2, 0)
    adjustments = {a.week_start: a.total_minutes for a in PayrollAdjustment.objects.all()}
    assert adjustments == {PAID: -2 * DAY, PAID + timedelta(weeks=1): -5 * DAY}
    assert list(PayrollRegisterLine.objects.values()) == lines  # the paid register: untouched

    with capture(execute=True):
        directory_admin.reactivate(org.hr, [org.dev1])
    back = AuditLog.objects.filter(entity_type="HoursAfterLastDay").latest("pk")
    assert back.after == {**back.after, "counted": True, "end_date": None}
    live = PayrollWeek.objects.filter(employee_code="DEV1", week_start=PAID).exclude(
        status="SUPERSEDED"
    )
    assert live.get().total_minutes == 5 * DAY and PayrollAdjustment.objects.count() == 4
    assert sync_payroll_counts(at=NOW) == (0, 0, 0)


def test_hr_sees_the_hours_after_the_last_day(
    org, make_week, login_as, django_capture_on_commit_callbacks
):
    """T-441: Admin → Employees → Hours after last working day lists each person with their last
    day, the days and hours and the week's status; the person's Admin page says it too; and
    an employees file that sets such an end date says in its preview whose hours will stop
    counting (D-213)."""
    make_week(org.dev2, LAST)
    end_employment(org.hr, org.dev2, LAST + timedelta(days=2), django_capture_on_commit_callbacks)
    client = login_as(org.hr)
    listing = client.get(reverse("admin:directory_employee_after_last_day")).content.decode()
    assert "DEV2 Sara Ng" in listing and "Wed 2026-09-30: 8.00 h (submitted)" in listing
    assert "24.00" in listing  # three days
    page = client.get(reverse("admin:directory_employee_change", args=[org.dev2.pk]))
    assert 'id="after-last-day-note"' in page.content.decode()
    empty = client.get(reverse("admin:directory_employee_after_last_day")).content
    assert b"after-last-day-link" not in empty  # the page itself; the link is on the list
    assert (
        'id="after-last-day-link"'
        in client.get(reverse("admin:directory_employee_changelist")).content.decode()
    )

    from tests.directory.integration.test_company_file import send
    from tests.importing import choose

    make_week(org.dev1, LAST)
    head = "User ID,E-mail,First name,Last name,Working from,Leaving date"
    data = f"{head}\nDEV1,dev1@yourcompany.com,John,Kim,2024-01-08,{LAST + timedelta(days=3)}\n"
    preview = choose(
        client, reverse("admin:directory_employee_import"), send(client, data.encode())
    )
    assert preview.context["preview"].uncounted == [("DEV1", "John Kim", 2, 2 * DAY)]
    assert 'id="import-uncounted"' in preview.content.decode()
