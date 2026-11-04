"""Which action sends which email, to whom, with what — and nothing when an action fails
(D-175). The clock is fixed_now: Wednesday 2026-10-21 10:00 company time (CDT)."""

from datetime import date, time, timedelta

import pytest
from django.db import transaction
from django.urls import reverse

from apps.notifications.models import EmailLog
from apps.timesheets.models import ChangeRequest
from apps.timesheets.services.approvals import approve_period
from tests.forms import form, leave, work

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])  # approving publishes

THIS_WEEK = date(2026, 10, 18)  # deadline Sat Oct 24 12:00
LAST_WEEK = date(2026, 10, 11)  # deadline passed; in the current pay period (Oct 11 + Oct 18)
PERIOD = date(2026, 9, 27)  # the last completed pay period: Sep 27 + Oct 4
WEEK2 = PERIOD + timedelta(weeks=1)
SITE = "http://127.0.0.1:8000"
FOOTER = "This is an automated message from Timesheets. Please don't reply."
PAY_WORDS = ("$", "salary", "pay rate", "hourly", "cost")


def days(week, n=5):
    """Monday … of the week (weeks start on Sunday, D-114)."""
    return [week + timedelta(days=1 + i) for i in range(n)]


def full_week(week, project, monday_end="17:00", **extra):
    rows = [work(d, "09:00", monday_end if i == 0 else "17:00", project) for i, d in
            enumerate(days(week))]  # fmt: skip
    return form(*rows, **extra)


def by_recipient(mailbox):
    return {m.to[0].split("@")[0]: m for m in mailbox}


def html(message):
    return message.alternatives[0][0]


def assert_plain(message):
    """Text and HTML both, the footer, and never any pay or cost data."""
    assert message.alternatives[0][1] == "text/html"
    for part in (message.body, html(message)):
        assert FOOTER in part
        assert not any(word in part.lower() for word in PAY_WORDS), part


def test_submitting_emails_the_employee_and_the_approver(
    org, project, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-277: submitting a week emails the employee (week, hours worked, leave, submitted at, a
    link to the week) and their manager ("John Kim submitted …", the hours, a link to Approvals),
    after the commit; refreshing or submitting again sends nothing more (D-175)."""
    rows = form(
        work(days(THIS_WEEK)[0], "09:00", "17:00", project), leave(days(THIS_WEEK)[1], "8"),
        action="submit",
    )  # fmt: skip
    client = login_as(org.dev1)
    with django_capture_on_commit_callbacks(execute=True):
        assert client.post(reverse("timesheet_week", args=[THIS_WEEK]), rows).status_code == 302
    mails = by_recipient(mail_on)
    assert set(mails) == {"dev1", "manager"}
    own, team = mails["dev1"], mails["manager"]
    assert own.subject == "Submitted: your timesheet for Sun Oct 18 – Sat Oct 24, 2026"
    for text in (
        "Hi John,",
        "You submitted your timesheet for Sun Oct 18 – Sat Oct 24, 2026.",
        "Hours worked: 8.00 h",
        "Leave: 8.00 h",
        "Submitted at: Wed Oct 21, 2026, 10:00 AM CDT",
        f"Open it: {SITE}/timesheets/2026-10-18/",
    ):
        assert text in own.body, text
    assert "Late" not in own.body
    assert f'href="{SITE}/timesheets/2026-10-18/"' in html(own) and "Hi John," in html(own)
    assert team.subject == "John Kim submitted the timesheet for Sun Oct 18 – Sat Oct 24, 2026"
    assert "Hi Priya," in team.body and "Total: 16.00 h" in team.body
    assert f"{SITE}/approvals/2026-10-11/DEV1/" in team.body
    for message in mail_on:
        assert_plain(message)
    logs = EmailLog.objects.order_by("pk")
    assert [(log.kind, log.status, log.recipient) for log in logs] == [
        ("SUBMITTED", "SENT", "dev1@yourcompany.com"),
        ("TEAM_SUBMITTED", "SENT", "manager@yourcompany.com"),
    ]
    assert all(log.timesheet.week_start == THIS_WEEK for log in logs)

    with django_capture_on_commit_callbacks(execute=True):
        client.get(reverse("timesheet_week", args=[THIS_WEEK]))  # refresh
        client.post(reverse("timesheet_week", args=[THIS_WEEK]), rows)  # refused: submitted
    assert len(mail_on) == 2 and EmailLog.objects.count() == 2


def test_change_request_unlock_and_resubmission(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-278: a change request emails the manager (who, which week, the reason, a link); the
    unlock emails the employee (open until when, the manager's note); the resubmission emails
    the employee and, instead of "submitted", tells the manager what changed since the unlock
    (hours before → after per day and row) and which request it answers (D-175)."""
    make_week(org.dev1, LAST_WEEK)  # 40 h, submitted
    employee = login_as(org.dev1)
    reason = "Monday ran until 18:00"
    with django_capture_on_commit_callbacks(execute=True):
        employee.post(reverse("request_change", args=[LAST_WEEK]), {"reason": reason})
    change = ChangeRequest.objects.get()
    [asked] = mail_on
    assert asked.to == ["manager@yourcompany.com"]
    assert asked.subject == (
        "John Kim asked for a change to the week of Sun Oct 11 – Sat Oct 17, 2026"
    )
    assert f'"{reason}"' in asked.body and f"{SITE}/approvals/requests/{change.pk}/" in asked.body

    manager = login_as(org.manager)
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(
            reverse("request_detail", args=[change.pk]), {"action": "unlock", "note": "Go ahead"}
        )
    unlocked = mail_on[1]
    assert unlocked.to == ["dev1@yourcompany.com"]
    until = "Fri Oct 23, 2026, 10:00 AM CDT"  # now + 48 h (D-21)
    assert unlocked.subject == (
        f"Unlocked: your timesheet for Sun Oct 11 – Sat Oct 17, 2026 until {until}"
    )
    assert f'Your request: "{reason}"' in unlocked.body
    assert 'Note from Priya Shah: "Go ahead"' in unlocked.body

    employee = login_as(org.dev1)
    url = reverse("timesheet_week", args=[LAST_WEEK])
    with django_capture_on_commit_callbacks(execute=True):
        employee.post(url, full_week(LAST_WEEK, project, "18:00"))  # draft first
        employee.post(url, full_week(LAST_WEEK, project, "18:00", action="submit"))
    mails = by_recipient(mail_on[2:])
    assert set(mails) == {"dev1", "manager"}
    assert "You resubmitted your timesheet" in mails["dev1"].body
    record = mails["manager"]
    assert record.subject == (
        "John Kim edited and resubmitted the timesheet for Sun Oct 11 – Sat Oct 17, 2026"
    )
    for text in (
        "It answers the change request unlocked by Priya Shah:",
        f'Reason: "{reason}"',
        'Note: "Go ahead"',
        "Mon Oct 12: 8.00 h → 9.00 h",
        "I-001-DEV: 40.00 h → 41.00 h",
        "Now: 41.00 h worked, 0.00 h leave, 41.00 h in total.",
    ):
        assert text in record.body, text
    assert "I-001-DEV" in html(record)
    assert not EmailLog.objects.filter(kind="TEAM_SUBMITTED").exists()
    for message in mail_on:
        assert_plain(message)


def test_rejection_and_resubmission(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-279: a rejection emails the employee the comment and how long each week is open; each
    resubmitted week tells the manager it answers that rejection — unchanged, or what changed
    (D-175)."""
    make_week(org.dev1, PERIOD)
    make_week(org.dev1, WEEK2)
    manager = login_as(org.manager)
    detail = reverse("approval_detail", args=[PERIOD, "DEV1"])
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(detail, {"action": "reject", "comment": "Add Friday's demo"})
    [rejected] = mail_on
    assert rejected.to == ["dev1@yourcompany.com"]
    assert rejected.subject == (
        "Changes needed: your pay period Sun Sep 27 – Sat Oct 10, 2026 was rejected"
    )
    assert "Priya Shah rejected your pay period" in rejected.body
    assert "\"Add Friday's demo\"" in rejected.body and "Add Friday&#x27;s demo" in html(rejected)
    for week in ("Sun Sep 27 – Sat Oct 3, 2026", "Sun Oct 4 – Sat Oct 10, 2026"):
        assert f"{week}: open until Fri Oct 23, 2026, 10:00 AM CDT" in rejected.body
    assert f"{SITE}/timesheets/2026-09-27/" in rejected.body

    employee = login_as(org.dev1)
    with django_capture_on_commit_callbacks(execute=True):
        employee.post(
            reverse("timesheet_week", args=[PERIOD]), full_week(PERIOD, project, action="submit")
        )
        employee.post(
            reverse("timesheet_week", args=[WEEK2]),
            full_week(WEEK2, project, "18:00", action="submit"),
        )
    records = [m for m in mail_on if m.to == ["manager@yourcompany.com"]]
    assert [m.subject.split(" the timesheet")[0] for m in records] == [
        "John Kim edited and resubmitted"
    ] * 2
    first, second = records
    assert "It answers the rejection by Priya Shah:" in first.body
    assert "\"Add Friday's demo\"" in first.body and "No hours changed." in first.body
    assert "It answers the rejection by Priya Shah:" in second.body  # period pending again
    assert "Mon Oct 5: 8.00 h → 9.00 h" in second.body


def test_approval_emails_the_employee(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-280: approving emails the employee both weeks, the total, who approved and when; a
    locked week approved without the employee's submission says so; HR approving the CEO emails
    the CEO, and the CEO's own submission goes to HR, the admin approver (D-11, D-175)."""
    make_week(org.dev1, PERIOD)
    make_week(org.dev1, WEEK2, days=4)  # 32 h
    manager = login_as(org.manager)
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(reverse("approval_detail", args=[PERIOD, "DEV1"]), {"action": "approve"})
    [approved] = mail_on
    assert approved.to == ["dev1@yourcompany.com"]
    assert approved.subject == "Approved: your pay period Sun Sep 27 – Sat Oct 10, 2026"
    for text in (
        "Priya Shah approved your pay period Sun Sep 27 – Sat Oct 10, 2026 on "
        "Wed Oct 21, 2026, 10:00 AM CDT.",
        "Sun Sep 27 – Sat Oct 3, 2026: 40.00 h worked, 0.00 h leave (40.00 h)",
        "Sun Oct 4 – Sat Oct 10, 2026: 32.00 h worked, 0.00 h leave (32.00 h)",
        "Total: 72.00 h (72.00 h worked, 0.00 h leave)",
        f"Open it: {SITE}/timesheets/",
    ):
        assert text in approved.body, text
    assert "You didn't submit" not in approved.body
    assert_plain(approved)
    assert EmailLog.objects.get(kind="APPROVED").period_start == PERIOD

    make_week(org.dev2, PERIOD)
    make_week(org.dev2, WEEK2, "DRAFT", days=3)  # never submitted: locked
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(
            reverse("approval_detail", args=[PERIOD, "DEV2"]),
            {"action": "approve", "confirm_unsubmitted": "1"},
        )
    locked = mail_on[1].body
    assert locked.count("You didn't submit this week") == 1
    assert locked.index("Sun Oct 4") < locked.index("You didn't submit this week")

    make_week(org.ceo, PERIOD)
    make_week(org.ceo, WEEK2)
    with django_capture_on_commit_callbacks(execute=True):
        approve_period(org.hr, org.ceo, PERIOD, now=fixed_now)
    ceo = mail_on[2]
    assert ceo.to == ["ceo@yourcompany.com"] and "Hana Reed approved" in ceo.body

    with django_capture_on_commit_callbacks(execute=True):
        login_as(org.ceo).post(
            reverse("timesheet_week", args=[THIS_WEEK]),
            form(work(days(THIS_WEEK)[0], "09:00", "17:00", project), action="submit"),
        )
    assert by_recipient(mail_on[3:]).keys() == {"ceo", "hr"}  # HR approves the CEO
    assert mail_on[-1].subject.startswith("Asha Rao submitted")


def test_bulk_approval_emails_each_approved_person(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-281: bulk approve emails each person it approved, and nobody it skipped (D-63)."""
    make_week(org.dev1, PERIOD)
    make_week(org.dev2, PERIOD, end=time(18))  # overtime: a flag, so bulk skips Sara
    for person in (org.dev1, org.dev2):
        make_week(person, WEEK2)
    with django_capture_on_commit_callbacks(execute=True):
        login_as(org.manager).post(
            reverse("approval_bulk"), {"period": PERIOD.isoformat(), "employee": ["DEV1", "DEV2"]}
        )
    assert [m.to for m in mail_on] == [["dev1@yourcompany.com"]]  # Sara has overtime: skipped
    assert mail_on[0].subject.startswith("Approved: your pay period")


def test_nothing_is_sent_when_an_action_fails_or_rolls_back(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-282: a refused action (entries that break a rule, an approval that isn't allowed yet)
    and an action whose transaction rolls back send nothing and log nothing; an email is sent
    only once the action has committed (D-175)."""
    clash = form(
        work(days(THIS_WEEK)[0], "09:00", "12:00", project),
        work(days(THIS_WEEK)[0], "11:00", "13:00", project),
        action="submit",
    )
    make_week(org.dev2, PERIOD)
    make_week(org.dev2, WEEK2, "REOPENED", reopen_until=fixed_now + timedelta(hours=5))
    with django_capture_on_commit_callbacks(execute=True):
        login_as(org.dev1).post(reverse("timesheet_week", args=[THIS_WEEK]), clash)
        login_as(org.manager).post(
            reverse("approval_detail", args=[PERIOD, "DEV2"]), {"action": "approve"}
        )  # week 2 is reopened: waits for Sara
    assert mail_on == [] and not EmailLog.objects.exists()

    make_week(org.dev1, PERIOD)
    make_week(org.dev1, WEEK2)
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        try:
            with transaction.atomic():
                approve_period(org.manager, org.dev1, PERIOD, now=fixed_now)
                raise RuntimeError("something after the approval failed")
        except RuntimeError:
            pass
    assert callbacks == [] and mail_on == []

    with django_capture_on_commit_callbacks() as callbacks:
        approve_period(org.manager, org.dev1, PERIOD, now=fixed_now)
        assert mail_on == []  # not before the commit
    for callback in callbacks:
        callback()
    assert [m.to for m in mail_on] == [["dev1@yourcompany.com"]]


def test_manager_edits_email_the_employee(
    org, project, make_week, login_as, fixed_now, mail_on, django_capture_on_commit_callbacks
):
    """T-283: Edit directly on a change request, and the edit from Approvals, email the employee
    who changed their week and the hours before → after (D-49, D-140, D-175)."""
    make_week(org.dev1, LAST_WEEK)
    login_as(org.dev1).post(reverse("request_change", args=[LAST_WEEK]), {"reason": "Long Monday"})
    change = ChangeRequest.objects.get()
    manager = login_as(org.manager)
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(
            reverse("request_edit", args=[change.pk]),
            full_week(LAST_WEEK, project, "18:00", note="Added your hour"),
        )
    [edited] = [m for m in mail_on if m.to == ["dev1@yourcompany.com"]]
    assert edited.subject == "Priya Shah edited your timesheet for Sun Oct 11 – Sat Oct 17, 2026"
    for text in (
        "on your change request.",
        'Your request: "Long Monday"',
        'Note from Priya Shah: "Added your hour"',
        "Mon Oct 12: 8.00 h → 9.00 h",
    ):
        assert text in edited.body, text

    make_week(org.dev2, PERIOD)
    edit_url = reverse("approval_week_edit", args=[PERIOD, "DEV2", PERIOD])
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(edit_url, form(work(days(PERIOD)[0], "09:00", "13:00", project)))
    from_approvals = mail_on[-1]
    assert from_approvals.to == ["dev2@yourcompany.com"]
    assert "while reviewing it in Approvals." in from_approvals.body
    assert "I-001-DEV: 40.00 h → 4.00 h" in from_approvals.body
    assert_plain(from_approvals)


def test_unlock_button_and_switched_off(
    org, project, login_as, fixed_now, mail_on, settings, django_capture_on_commit_callbacks
):
    """T-284: Unlock on the approvals page emails the employee (no request to quote); with
    NOTIFICATIONS_ENABLED=False the same actions send and log nothing (D-175)."""
    manager = login_as(org.manager)
    detail = reverse("approval_detail", args=[LAST_WEEK, "DEV2"])
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(detail, {"action": "unlock", "week": LAST_WEEK.isoformat()})
    [unlocked] = mail_on
    assert unlocked.to == ["dev2@yourcompany.com"]
    assert "Priya Shah unlocked your timesheet for Sun Oct 11 – Sat Oct 17, 2026" in unlocked.body
    assert "Your request" not in unlocked.body

    settings.NOTIFICATIONS_ENABLED = False
    with django_capture_on_commit_callbacks(execute=True):
        manager.post(
            reverse("approval_detail", args=[LAST_WEEK, "DEV1"]),
            {"action": "unlock", "week": LAST_WEEK.isoformat()},
        )
        login_as(org.dev1).post(
            reverse("timesheet_week", args=[LAST_WEEK]),
            full_week(LAST_WEEK, project, action="submit"),
        )
    assert len(mail_on) == 1 and EmailLog.objects.count() == 1
