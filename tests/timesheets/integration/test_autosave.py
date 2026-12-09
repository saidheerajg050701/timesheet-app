"""Autosave on the weekly grid (Change 15, D-181): Save draft without the button. The clock is
fixed_now: Wednesday 2026-10-21 10:00 company time, in the week of Sunday Oct 18."""

from datetime import date, timedelta

import pytest
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.timesheets.models import TimeEntry, Timesheet
from apps.timesheets.services.changes import raise_request
from tests.forms import form, leave, work

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

WEEK = date(2026, 10, 18)
MONDAY, TUESDAY = WEEK + timedelta(days=1), WEEK + timedelta(days=2)
LAST_WEEK = date(2026, 10, 11)
PERIOD = date(2026, 9, 27)  # a finished pay period: its weeks can be approved


def autosave_url(week=WEEK):
    return reverse("timesheet_autosave", args=[week])


def test_autosave_is_save_draft_without_the_button(org, project, login_as, fixed_now):
    """T-312: the grid's autosave saves the week as a draft through save_week with Save draft's
    checks: a broken rule saves nothing and is reported; it never submits, whatever is posted;
    it writes nothing when nothing changed or when a week that hasn't been started is still
    empty; a draft's autosave leaves no audit row, like Save draft (D-181)."""
    client = login_as(org.dev1)
    morning = work(MONDAY, "09:00", "12:00", project)
    response = client.post(autosave_url(), form(morning))
    answer = response.json()
    assert response.status_code == 200
    assert (answer["saved"], answer["changed"], answer["at"]) == (True, True, "10:00 AM")
    assert 'id="week-status"' in answer["badges"] and ">Draft<" in answer["badges"]
    sheet = Timesheet.objects.get(employee=org.dev1, week_start=WEEK)
    assert sheet.status == "DRAFT" and sheet.entries.count() == 1
    first_ids = set(sheet.entries.values_list("pk", flat=True))

    again = client.post(autosave_url(), form(morning)).json()
    assert (again["saved"], again["changed"]) == (True, False)
    assert set(sheet.entries.values_list("pk", flat=True)) == first_ids  # nothing rewritten

    submit = client.post(autosave_url(), form(morning, leave(TUESDAY, "8"), action="submit"))
    sheet.refresh_from_db()
    assert submit.json()["changed"] is True and sheet.entries.count() == 2
    assert sheet.status == "DRAFT" and sheet.submitted_at is None  # never a submit

    overlap = client.post(
        autosave_url(), form(morning, work(MONDAY, "11:00", "13:00", project, reason="Clash"))
    )
    assert overlap.status_code == 400
    assert overlap.json()["saved"] is False and "overlap" in overlap.json()["errors"][0]
    typo = client.post(autosave_url(), form(work(MONDAY, "12:00", "09:00", project)))
    assert typo.status_code == 400 and typo.json()["errors"]
    assert sheet.entries.count() == 2  # nothing was saved by either

    assert AuditLog.objects.filter(entity_type="Timesheet").count() == 0
    assert client.get(autosave_url()).status_code == 405

    other = login_as(org.dev2)  # a week that hasn't been started stays that way
    empty = other.post(autosave_url(), form()).json()
    assert (empty["saved"], empty["changed"]) == (True, False) and ">Not started<" in empty[
        "badges"
    ]
    assert not Timesheet.objects.filter(employee=org.dev2).exists()


def test_autosave_never_touches_a_week_that_cannot_be_changed(
    org, project, make_week, login_as, fixed_now
):
    """T-313: autosave is refused (403, nothing written) for a submitted, a locked and an
    approved week, and a future week isn't there (404); it only ever saves the logged-in
    person's own week; only the employee's own editable week page carries the autosave
    address — a read-only week and the manager's Edit directly and Approvals edit pages have
    none, so a manager's edit stays an explicit save (D-181)."""
    rows = form(work(LAST_WEEK + timedelta(days=1), "09:00", "10:00", project))
    client = login_as(org.dev1)

    submitted = make_week(org.dev1, LAST_WEEK)
    before = list(submitted.entries.values_list("pk", "minutes"))
    refused = client.post(autosave_url(LAST_WEEK), rows)
    assert refused.status_code == 403
    assert refused.json() == {
        "saved": False,
        "locked": True,
        "errors": ["This week is submitted and can't be changed."],
    }
    assert list(submitted.entries.values_list("pk", "minutes")) == before

    locked = make_week(org.dev2, LAST_WEEK, "DRAFT")  # its Saturday deadline has passed
    refused = login_as(org.dev2).post(autosave_url(LAST_WEEK), rows)
    assert refused.status_code == 403 and "locked" in refused.json()["errors"][0]
    assert locked.entries.count() == 5

    make_week(org.dev1, PERIOD, "APPROVED")
    approved_rows = form(work(PERIOD + timedelta(days=1), "09:00", "10:00", project))
    client = login_as(org.dev1)  # one browser: logging in as someone else replaces it
    refused = client.post(autosave_url(PERIOD), approved_rows)
    assert refused.status_code == 403 and "approved" in refused.json()["errors"][0]
    assert Timesheet.objects.get(employee=org.dev1, week_start=PERIOD).status == "APPROVED"
    assert client.post(autosave_url(WEEK + timedelta(weeks=1)), form()).status_code == 404

    # The address has no employee in it: a manager posting to it saves their own week.
    manager = login_as(org.manager)
    manager.post(autosave_url(), form(work(MONDAY, "09:00", "10:00", project)))
    assert Timesheet.objects.filter(employee=org.manager, week_start=WEEK).exists()
    assert not Timesheet.objects.filter(employee=org.dev1, week_start=WEEK).exists()

    client = login_as(org.dev1)
    own = client.get(reverse("timesheet_week", args=[WEEK])).content.decode()
    assert f'data-autosave-url="{autosave_url()}"' in own and 'id="autosave-note"' in own
    read_only = client.get(reverse("timesheet_week", args=[LAST_WEEK])).content.decode()
    assert "data-autosave-url" not in read_only and 'id="autosave-note"' not in read_only
    request = raise_request(org.dev1, LAST_WEEK, "Friday is wrong", now=fixed_now)
    manager = login_as(org.manager)
    direct = manager.get(reverse("request_edit", args=[request.pk])).content.decode()
    from_approvals = manager.get(
        reverse("approval_week_edit", args=[PERIOD, "DEV2", PERIOD])
    ).content.decode()
    for page in (direct, from_approvals):
        assert 'id="week-form"' in page and "data-autosave-url" not in page


def test_autosave_audit_rows_and_no_email(
    org, project, make_week, login_as, mail_on, django_capture_on_commit_callbacks, fixed_now
):
    """T-314: an autosave sends no email. On a draft it writes no audit row; on a reopened
    week each autosave that changes the entries writes one UPDATE row with before / after,
    marked "autosave", and none when nothing changed; Save draft's own row isn't marked
    (D-181, D-51)."""
    client = login_as(org.dev1)
    with django_capture_on_commit_callbacks(execute=True):
        client.post(autosave_url(), form(work(MONDAY, "09:00", "12:00", project)))
        client.post(autosave_url(), form(work(MONDAY, "09:00", "13:00", project)))
    assert TimeEntry.objects.get(timesheet__week_start=WEEK).minutes == 240
    assert AuditLog.objects.count() == 0 and mail_on == []

    reopened = make_week(
        org.dev1, LAST_WEEK, "REOPENED", days=1, reopen_until=fixed_now + timedelta(hours=5)
    )
    monday = LAST_WEEK + timedelta(days=1)
    longer = form(work(monday, "09:00", "18:00", project))
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(autosave_url(LAST_WEEK), longer).json()["changed"] is True
        assert client.post(autosave_url(LAST_WEEK), longer).json()["changed"] is False
    row = AuditLog.objects.get()
    assert (row.action, row.entity_type, row.entity_id) == ("UPDATE", "Timesheet", str(reopened.pk))
    assert row.actor == org.dev1 and row.after["autosave"] is True
    assert row.before["entries"][0]["end"] == "17:00" and row.after["entries"][0]["end"] == "18:00"
    reopened.refresh_from_db()
    assert reopened.status == "REOPENED" and reopened.submitted_at is not None  # not resubmitted

    with django_capture_on_commit_callbacks(execute=True):
        client.post(
            reverse("timesheet_week", args=[LAST_WEEK]),
            form(work(monday, "09:00", "16:00", project)),
        )
    by_button = AuditLog.objects.latest("pk")
    assert AuditLog.objects.count() == 2 and "autosave" not in by_button.after
    assert mail_on == []
