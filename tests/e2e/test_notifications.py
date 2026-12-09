"""Browser test: the emails of a real submit → approve (D-175)."""

from datetime import timedelta

from django.urls import reverse
from playwright.sync_api import expect

from apps.notifications.models import EmailLog
from tests.e2e.conftest import E2E, THIS_WEEK
from tests.e2e.helpers import forget_toasts, status_of, week_url

pytestmark = E2E
LAST_WEEK = THIS_WEEK - timedelta(weeks=1)  # Oct 11: with Oct 18, the current pay period


def test_submit_then_approve_sends_three_emails(e2e_org, make_week, open_as, settings, mailoutbox):
    """T-295: E2E John submits his week in the browser and Priya approves the pay period:
    Django's test mailbox has John's "Submitted", Priya's "John Kim submitted" and John's
    "Approved" — each logged as sent, nothing really sent (D-175)."""
    settings.NOTIFICATIONS_ENABLED = True
    make_week(e2e_org.dev1, LAST_WEEK)  # week 1 already submitted
    make_week(e2e_org.dev1, THIS_WEEK, "DRAFT")
    employee = open_as(e2e_org.dev1)
    employee.goto(week_url(THIS_WEEK))
    employee.get_by_role("button", name="Submit").click()
    expect(status_of(employee)).to_have_text("Submitted")

    manager = open_as(e2e_org.manager)
    manager.goto(reverse("approval_detail", args=[LAST_WEEK, "DEV1"]))
    forget_toasts(manager)
    manager.get_by_role("button", name="Approve both weeks").click()
    expect(manager.get_by_role("alert")).to_have_text("Approved John's period.")

    assert [(m.to, m.subject) for m in mailoutbox] == [
        (["dev1@yourcompany.com"], "Submitted: your timesheet for Sun Oct 18 – Sat Oct 24, 2026"),
        (
            ["manager@yourcompany.com"],
            "John Kim submitted the timesheet for Sun Oct 18 – Sat Oct 24, 2026",
        ),
        (["dev1@yourcompany.com"], "Approved: your pay period Sun Oct 11 – Sat Oct 24, 2026"),
    ]
    assert "Total: 80.00 h" in mailoutbox[2].body
    assert list(EmailLog.objects.order_by("pk").values_list("kind", "status")) == [
        ("SUBMITTED", "SENT"),
        ("TEAM_SUBMITTED", "SENT"),
        ("APPROVED", "SENT"),
    ]
