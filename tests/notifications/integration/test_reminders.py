"""The Friday reminder: who, once per week, the command and its schedule (D-175)."""

from datetime import date, datetime, timedelta
from io import StringIO
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.audit.models import AuditLog
from apps.notifications.models import EmailLog
from apps.notifications.services.reminders import send_reminders
from tests.factories import EmployeeFactory, UserFactory

pytestmark = pytest.mark.django_db

TZ = ZoneInfo("America/Chicago")
THIS_WEEK = date(2026, 10, 18)  # Sun Oct 18 – Sat Oct 24; deadline Sat 12:00
FRIDAY = datetime(2026, 10, 23, 9, 0, tzinfo=TZ)
NO_ACCOUNT = 6  # ceo, hr, director, ops_manager, finance, payroll in `org` have no login


@pytest.fixture
def week(org, make_week):
    """John submitted; Sara has a 2-day draft; Priya hasn't started; Lena left the company;
    one person starts on Saturday, one left last week — all with login accounts."""
    for person in (org.dev1, org.dev2, org.manager, org.ops1):
        UserFactory(employee=person)
    make_week(org.dev1, THIS_WEEK)
    make_week(org.dev2, THIS_WEEK, "DRAFT", days=2)
    org.ops1.status = "INACTIVE"
    org.ops1.save()
    UserFactory(employee=EmployeeFactory(hire_date=date(2026, 10, 24)))  # Saturday only
    UserFactory(employee=EmployeeFactory(end_date=date(2026, 10, 17)))  # left before the week
    return org


def sent_to(mailbox):
    return sorted(m.to[0] for m in mailbox)


def test_reminder_goes_to_who_hasnt_submitted(week, mail_on):
    """T-285: Friday's reminder goes to every ACTIVE person with a login who is employed on a
    weekday of the week and hasn't submitted it (Not started, Draft, Reopened): the deadline,
    hours entered so far vs expected, a link. Submitted, inactive, not-employed people get
    nothing; people with no login account are logged as skipped (D-75, D-175)."""
    run = send_reminders(FRIDAY, system_actor="notifications")
    assert sent_to(mail_on) == ["dev2@yourcompany.com", "manager@yourcompany.com"]
    sara = next(m for m in mail_on if m.to == ["dev2@yourcompany.com"])
    assert sara.subject == (
        "Reminder: submit your timesheet for Sun Oct 18 – Sat Oct 24, 2026 by Saturday 12:00 PM"
    )
    for text in (
        "Hi Sara,",
        "isn't submitted yet (Draft).",
        "Please submit it by Sat Oct 24, 2026, 12:00 PM CDT.",
        "Hours entered so far: 16.00 h of 40.00 h expected.",
        "http://127.0.0.1:8000/timesheets/2026-10-18/",
    ):
        assert text in sara.body, text
    priya = next(m for m in mail_on if m.to == ["manager@yourcompany.com"])
    assert "(Not started)" in priya.body and "0.00 h of 40.00 h" in priya.body
    skipped = EmailLog.objects.filter(status="SKIPPED")
    assert skipped.count() == NO_ACCOUNT and {s.error for s in skipped} == {"No login account."}
    assert (run.count("sent"), run.count("skipped")) == (2, NO_ACCOUNT)
    assert not EmailLog.objects.filter(employee__in=[week.dev1, week.ops1]).exists()


def test_reminder_to_everyone(week, mail_on, settings):
    """T-286: with REMINDER_AUDIENCE=all, people who already submitted get it too, saying their
    week is submitted (D-175)."""
    settings.REMINDER_AUDIENCE = "all"
    send_reminders(FRIDAY, system_actor="notifications")
    assert sent_to(mail_on) == [
        "dev1@yourcompany.com", "dev2@yourcompany.com", "manager@yourcompany.com"
    ]  # fmt: skip
    john = next(m for m in mail_on if m.to == ["dev1@yourcompany.com"])
    assert john.subject == "Your timesheet for Sun Oct 18 – Sat Oct 24, 2026 is submitted"
    assert "is submitted (Submitted). Thank you!" in john.body


def test_reminder_once_per_week_and_audited(week, mail_on):
    """T-287: a person gets the reminder once per week, however often it runs; each run writes
    one audit row with its counts (system actor "notifications"); next week's run sends again
    (D-14, D-175)."""
    send_reminders(FRIDAY, system_actor="notifications")
    again = send_reminders(FRIDAY + timedelta(hours=2), system_actor="notifications")
    assert len(mail_on) == 2
    assert (again.count("sent"), again.count("already sent")) == (0, 2 + NO_ACCOUNT)
    runs = AuditLog.objects.filter(action="NOTIFY").order_by("pk")
    assert [r.after for r in runs] == [
        {"week_start": "2026-10-18", "audience": "unsubmitted", "sent": 2,
         "skipped": NO_ACCOUNT, "failed": 0, "already_sent": 0},
        {"week_start": "2026-10-18", "audience": "unsubmitted", "sent": 0,
         "skipped": 0, "failed": 0, "already_sent": 2 + NO_ACCOUNT},
    ]  # fmt: skip
    assert {(r.system_actor, r.actor_id, r.entity_type) for r in runs} == {
        ("notifications", None, "EmailReminders")
    }
    send_reminders(FRIDAY + timedelta(weeks=1), system_actor="notifications")
    assert len(mail_on) == 2 + 4  # next week: John and the Saturday starter too


def run(*args):
    out = StringIO()
    call_command("send_timesheet_reminders", *args, stdout=out)
    return out.getvalue()


def test_reminder_command(week, mail_on, settings):
    """T-288: `send_timesheet_reminders` — --dry-run lists who would get it and sends and records
    nothing; --now pretends a company time; --scheduled sends only from Friday REMINDER_TIME
    until the Saturday 12:00 deadline; after the deadline nobody is reminded; with
    notifications off nothing is sent (D-175)."""
    dry = run("--dry-run", "--now", "2026-10-23 09:00")
    assert "Week of Sun Oct 18 – Sat Oct 24, 2026 — deadline Sat Oct 24, 2026, 12:00 PM CDT" in dry
    assert "would send   Sara" in dry and "skipped      Asha Rao" in dry
    assert "Dry run: 8 person(s); nothing sent or recorded." in dry
    assert mail_on == [] and not EmailLog.objects.exists()
    assert not AuditLog.objects.filter(action="NOTIFY").exists()

    thursday = run("--scheduled", "--now", "2026-10-22 09:00")
    opens = "Not sent: the scheduled reminder goes out from Fri Oct 23, 2026, 9:00 AM CDT"
    assert opens in thursday
    early = run("--scheduled", "--now", "2026-10-23 08:59")
    assert "Not sent" in early and mail_on == []

    sent = run("--scheduled", "--now", "2026-10-24 08:00")  # the Mac woke up on Saturday
    assert "Sent 2, skipped 6, failed 0, already sent 0." in sent and len(mail_on) == 2
    assert "already sent" in run("--now", "2026-10-24 11:00")
    late = run("--now", "2026-10-24 12:00")  # the deadline: weeks are locked now
    assert "Sent 0, skipped 0, failed 0, already sent 0." in late
    assert "Not sent" in run("--scheduled", "--now", "2026-10-26 09:00")  # Monday
    assert len(mail_on) == 2

    settings.NOTIFICATIONS_ENABLED = False
    assert "Notifications are off" in run("--now", "2026-10-30 09:00")
    assert len(mail_on) == 2
    with pytest.raises(CommandError, match="--now must look like"):
        run("--now", "Friday")
