"""Queue an email after the action commits; deliver each one at most once (D-175).

The timesheet services call notifications/services/events.py inside their transaction. Each
event only registers its emails with transaction.on_commit, as the payroll hooks do (D-65): if
the action fails or rolls back, nothing is sent. After the commit every recipient gets an
EmailLog row with a fixed key; a key that is already there is never sent again, except an
attempt that failed or was cut off. One recipient failing never stops the others, and a mail
problem never undoes or blocks the action that has already been saved.
"""

import logging
from dataclasses import dataclass
from datetime import timedelta
from functools import partial

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.utils import timezone

from apps.notifications.models import EmailLog
from apps.notifications.services.safety import recipient_problem, transport_problem
from apps.notifications.services.switch import enabled

logger = logging.getLogger(__name__)

SENT, SKIPPED, FAILED, ALREADY_SENT = "sent", "skipped", "failed", "already sent"
# A QUEUED row this old was cut off mid-send (e.g. the app stopped) and may be tried again.
STALE_QUEUED = timedelta(minutes=10)


@dataclass
class Email:
    kind: str
    key: str
    employee: object  # the recipient (directory.Employee)
    subject: str
    text: str
    html: str
    timesheet: object = None
    period_start: object = None
    change_request: object = None
    skip: str = ""  # a reason not to send at all, e.g. "No login account."


def queue(build, *args, **kwargs):
    """After the current transaction commits: build(*args, **kwargs) → [Email], then deliver
    each. Does nothing while notifications are off or suppressed."""
    if not enabled():
        return
    transaction.on_commit(
        partial(_build_and_deliver, build, *args, **kwargs), using="default", robust=True
    )


def _build_and_deliver(build, *args, **kwargs):
    try:
        emails = build(*args, **kwargs)
    except Exception:  # the action is saved; a broken email must not look like a failed action
        logger.exception("Building the %s email(s) failed; nothing was sent.", build.__name__)
        return
    for email in emails:
        deliver(email)


def deliver(email):
    """Send one email unless its key was already sent; returns SENT, SKIPPED, FAILED or
    ALREADY_SENT. Never raises for a mail problem."""
    log, created = EmailLog.objects.get_or_create(
        key=email.key,
        defaults={
            "kind": email.kind,
            "recipient": email.employee.email,
            "employee": email.employee,
            "subject": email.subject[:200],
            "timesheet": email.timesheet,
            "period_start": email.period_start,
            "change_request": email.change_request,
        },
    )
    if not created and not _may_retry(log):
        return ALREADY_SENT
    if problem := email.skip or recipient_problem(email.employee):
        return _finish(log, EmailLog.Status.SKIPPED, problem, SKIPPED)
    if problem := transport_problem():
        logger.error("Email refused: %s", problem)
        return _finish(log, EmailLog.Status.FAILED, problem, FAILED)
    _finish(log, EmailLog.Status.QUEUED, "", None)
    message = EmailMultiAlternatives(
        email.subject, email.text, settings.DEFAULT_FROM_EMAIL, [email.employee.email]
    )
    message.attach_alternative(email.html, "text/html")
    try:
        message.send()
    except Exception as exc:  # the server is down, refused us, timed out …
        error = f"{type(exc).__name__}: {exc}"
        logger.warning("Email %s to %s failed: %s", email.kind, email.employee.email, error)
        return _finish(log, EmailLog.Status.FAILED, error, FAILED)
    log.sent_at = timezone.now()
    return _finish(log, EmailLog.Status.SENT, "", SENT)


def _may_retry(log):
    if log.status == EmailLog.Status.FAILED:
        return True
    return log.status == EmailLog.Status.QUEUED and timezone.now() - log.created_at > STALE_QUEUED


def _finish(log, status, error, outcome):
    log.status = status
    log.error = error[:300]
    log.save(update_fields=["status", "error", "sent_at"])
    return outcome
