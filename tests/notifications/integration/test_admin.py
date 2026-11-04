"""The email log in the admin: read-only, admins only; Send reminders now; previews (D-175)."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.notifications.models import EmailLog
from apps.notifications.services.send import Email, deliver
from tests.factories import UserFactory

pytestmark = pytest.mark.django_db

FRIDAY = datetime(2026, 10, 23, 9, 0, tzinfo=ZoneInfo("America/Chicago"))
LOG = "admin:notifications_emaillog_changelist"
SEND = "admin:notifications_emaillog_send_reminders"
PREVIEW = "admin:notifications_emaillog_preview"


def test_email_log_is_read_only_and_for_admins(org, login_as, mail_on):
    """T-291: the email log lists every email (filter by kind and status, search by recipient)
    for admins only — a manager gets 403 — and nothing can be added, changed or deleted
    (D-87, D-175)."""
    deliver(Email("SUBMITTED", "k:1", org.dev1, "Submitted: your week", "t", "<p>h</p>"))
    for person in (org.manager, org.dev1):
        assert login_as(person).get(reverse(LOG)).status_code == 403
    client = login_as(org.hr)
    page = client.get(reverse(LOG), {"kind__exact": "SUBMITTED", "status__exact": "SENT"})
    html = page.content.decode()
    assert page.status_code == 200 and "Submitted: your week" in html
    assert "dev1@yourcompany.com" in client.get(reverse(LOG), {"q": "dev1@"}).content.decode()
    assert 'id="send-reminders"' in html and 'id="preview-emails"' in html
    log = EmailLog.objects.get()
    assert client.get(reverse("admin:notifications_emaillog_add")).status_code == 403
    change = reverse("admin:notifications_emaillog_change", args=[log.pk])
    assert client.post(change, {"recipient": "x@yourcompany.com"}).status_code == 403
    delete = reverse("admin:notifications_emaillog_delete", args=[log.pk])
    assert client.post(delete, {"post": "yes"}).status_code == 403
    log.refresh_from_db()
    assert log.recipient == "dev1@yourcompany.com"


def test_send_reminders_now(org, make_week, login_as, mail_on, settings):
    """T-292: "Send reminders now" shows who would get this week's reminder (sending nothing),
    then sends it with the same once-per-week rule and an audit row naming the admin; with
    notifications off it says so and sends nothing (D-175)."""
    for person in (org.dev2, org.manager):
        UserFactory(employee=person)
    make_week(org.dev2, date(2026, 10, 18), "DRAFT", days=2)
    client = login_as(org.hr)
    with time_machine.travel(FRIDAY, tick=False):
        page = client.get(reverse(SEND)).content.decode()
        assert "Sun Oct 18 – Sat Oct 24, 2026" in page and "would send" in page
        assert "Send 3 reminders now" in page and mail_on == []  # HR has a login too
        response = client.post(reverse(SEND))
        assert response.url == reverse(LOG)
        assert sorted(m.to[0] for m in mail_on) == [
            "dev2@yourcompany.com", "hr@yourcompany.com", "manager@yourcompany.com"
        ]  # fmt: skip
        audit = AuditLog.objects.get(action="NOTIFY")
        assert audit.actor == org.hr and audit.after["sent"] == 3
        client.post(reverse(SEND))  # again: nobody twice
        assert len(mail_on) == 3
        assert AuditLog.objects.get(action="NOTIFY", after__sent=0).after["already_sent"] > 0
        assert "already sent" in client.get(reverse(SEND)).content.decode()

        settings.NOTIFICATIONS_ENABLED = False
        assert 'id="notifications-off"' in client.get(reverse(SEND)).content.decode()
        message = client.post(reverse(SEND), follow=True).content.decode()
        assert "Notifications are off" in message and len(mail_on) == 3
    assert login_as(org.manager).post(reverse(SEND)).status_code == 403


def test_preview_every_email(org, login_as):
    """T-293: the admin previews every email with made-up names — subject, HTML and plain text —
    with no pay data, and nothing saved or sent (D-175)."""
    client = login_as(org.hr)
    for kind in EmailLog.Kind.values:
        page = client.get(reverse(PREVIEW), {"kind": kind}).content.decode()
        assert 'id="preview-subject"' in page and "Hi Sara," in page, kind
        assert "$" not in page.split('id="preview-subject"')[1], kind
    approved = client.get(reverse(PREVIEW), {"kind": "APPROVED"}).content.decode()
    assert 'srcdoc="&lt;!doctype html&gt;' in approved  # the email, escaped into the frame
    assert approved.count("You didn&#x27;t submit this week") == 2  # HTML and plain text
    fallback = client.get(reverse(PREVIEW), {"kind": "NOPE"}).content.decode()
    assert "Reminder: submit your timesheet" in fallback
    assert not EmailLog.objects.exists()
    assert login_as(org.manager).get(reverse(PREVIEW)).status_code == 403
