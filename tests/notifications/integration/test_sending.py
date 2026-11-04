"""Sending: after commit only, at most once per key, failures recorded, never blocking (D-175)."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import EmailLog
from apps.notifications.services.send import (
    ALREADY_SENT,
    FAILED,
    SENT,
    SKIPPED,
    Email,
    deliver,
    queue,
)
from apps.notifications.services.switch import suppressed
from tests.factories import EmployeeFactory

pytestmark = pytest.mark.django_db
SEND = "django.core.mail.EmailMultiAlternatives.send"


def email(person, key="test:1", **extra):
    return Email("SUBMITTED", key, person, "Subject", "Text body", "<p>HTML body</p>", **extra)


def test_each_key_is_sent_at_most_once(mail_on):
    """T-274: an email is sent once per key — repeating it sends nothing and says "already
    sent"; a failed attempt (mail server down) is recorded and may be retried; an attempt cut
    off mid-send is retried after 10 minutes; plain text + HTML both go out (D-175)."""
    person = EmployeeFactory(email="sara@yourcompany.com")
    assert deliver(email(person)) == SENT
    assert deliver(email(person)) == ALREADY_SENT
    assert len(mail_on) == 1
    message = mail_on[0]
    assert message.to == ["sara@yourcompany.com"]
    assert message.from_email == "timesheets@yourcompany.com"
    assert message.body == "Text body" and message.alternatives[0][1] == "text/html"
    log = EmailLog.objects.get(key="test:1")
    assert (log.status, log.employee, log.sent_at is not None) == ("SENT", person, True)

    with mock.patch(SEND, side_effect=ConnectionRefusedError("[Errno 61] Connection refused")):
        assert deliver(email(person, "test:2")) == FAILED
    failed = EmailLog.objects.get(key="test:2")
    assert failed.status == "FAILED" and "Connection refused" in failed.error
    assert deliver(email(person, "test:2")) == SENT  # tried again: the server is back
    assert EmailLog.objects.get(key="test:2").status == "SENT"

    EmailLog.objects.create(key="test:3", kind="SUBMITTED", recipient=person.email,
                            employee=person, subject="Cut off")  # fmt: skip
    assert deliver(email(person, "test:3")) == ALREADY_SENT  # may still be sending
    old = timezone.now() - timedelta(minutes=11)
    EmailLog.objects.filter(key="test:3").update(created_at=old)
    assert deliver(email(person, "test:3")) == SENT
    assert len(mail_on) == 3


def test_skips_and_failures_never_stop_the_others(mail_on, settings):
    """T-275: a non-company address and an inactive person are SKIPPED, an external mail server
    is refused (FAILED, nothing sent), and one recipient failing doesn't stop the next (D-175)."""
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"
    outsider = EmployeeFactory(email="sara@gmail.com")
    gone = EmployeeFactory(email="gone@yourcompany.com", status="INACTIVE")
    assert deliver(email(outsider, "a")) == SKIPPED
    assert deliver(email(gone, "b")) == SKIPPED
    assert EmailLog.objects.get(key="a").error.startswith("Not a company address")
    assert EmailLog.objects.get(key="b").error == "Inactive employee."
    no_account = deliver(email(EmployeeFactory(), "c", skip="No login account."))
    assert no_account == SKIPPED

    first = EmployeeFactory(email="first@yourcompany.com")
    second = EmployeeFactory(email="second@yourcompany.com")
    real_send = EmailMultiAlternatives.send

    def flaky(message, *args, **kwargs):
        if message.to == ["first@yourcompany.com"]:
            raise TimeoutError("timed out")
        return real_send(message, *args, **kwargs)

    with mock.patch(SEND, autospec=True, side_effect=flaky):
        outcomes = [deliver(email(first, "d")), deliver(email(second, "e"))]
    assert outcomes == [FAILED, SENT]
    assert [m.to for m in mail_on] == [["second@yourcompany.com"]]

    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "smtp.gmail.com"
    with mock.patch(SEND) as send:
        assert deliver(email(second, "f")) == FAILED
    send.assert_not_called()  # refused before any connection is made
    assert "is not this Mac" in EmailLog.objects.get(key="f").error


def test_queued_emails_wait_for_the_commit(mail_on, settings, django_capture_on_commit_callbacks):
    """T-276: a queued email is built and sent only after the transaction commits — never if it
    rolls back; nothing is queued while NOTIFICATIONS_ENABLED is False or inside suppressed();
    a broken email is logged and never undoes the saved action (D-175)."""
    person = EmployeeFactory(email="sara@yourcompany.com")
    build = mock.Mock(return_value=[email(person)])
    build.__name__ = "test_emails"

    with django_capture_on_commit_callbacks() as callbacks:
        with transaction.atomic():
            queue(build, 42)
        assert build.call_count == 0 and mail_on == []  # not before the commit
    assert len(callbacks) == 1
    callbacks[0]()
    build.assert_called_once_with(42)
    assert len(mail_on) == 1

    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        try:
            with transaction.atomic():
                queue(build, 43)
                raise RuntimeError("the action failed")
        except RuntimeError:
            pass
    assert callbacks == [] and len(mail_on) == 1  # rolled back: nothing

    with django_capture_on_commit_callbacks() as callbacks:
        with suppressed():
            queue(build, 44)
        settings.NOTIFICATIONS_ENABLED = False
        queue(build, 45)
    assert callbacks == []

    settings.NOTIFICATIONS_ENABLED = True
    broken = mock.Mock(side_effect=KeyError("worked_minutes"), __name__="broken_emails")
    with django_capture_on_commit_callbacks(execute=True):
        queue(broken, 46)  # logged; no exception reaches the action
    assert len(mail_on) == 1
