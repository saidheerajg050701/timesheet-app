"""Invitations to sign up (Change 16, D-198): HR sends, resends and revokes them; a person
signs up only through one. The links themselves are services/links.py; the email goes through
apps/notifications after the commit and holds no role and no pay (D-175)."""

from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from apps.directory.models import AccountLink, Employee
from apps.directory.services import links
from apps.directory.services.signup import check_eligibility, create_account

INVITATION = AccountLink.Kind.INVITATION
BATCH = 100  # "Invite everyone": at most this many per click, so a page never takes minutes


def email_problem():
    """Why no invitation can be emailed right now, or ""."""
    from apps.notifications.services.safety import transport_problem
    from apps.notifications.services.switch import enabled

    if not enabled():
        return (
            "Email is off, and an invitation is an email: set NOTIFICATIONS_ENABLED=True (in .env, "
            "or docker.env in Docker) and restart the app."
        )
    return transport_problem() or ""


def invite(actor, employee, *, now):
    """Send the employee an invitation, replacing an earlier open one. Raises ValidationError."""
    from apps.notifications.services import events  # imported on use, as the other services do

    if problem := email_problem():
        raise ValidationError(problem)
    eligibility = check_eligibility(employee)
    if not eligibility.ok:
        raise ValidationError(f"{employee}: {eligibility.message}")
    with transaction.atomic():
        link, token = links.issue(
            INVITATION,
            employee,
            lifetime=timedelta(days=settings.INVITATION_DAYS),
            now=now,
            created_by=actor,
        )
        events.invitation_sent(link, token)
    return link


def mail_failure(link):
    """The mail server's answer when the email of this link failed, or ""."""
    from apps.notifications.models import EmailLog

    log = EmailLog.objects.filter(key=f"account-link:{link.pk}").first()
    return log.error or log.status if log and log.status != EmailLog.Status.SENT else ""


@dataclass
class Everyone:
    """Who "Invite everyone without an account" would invite, and who not."""

    to_invite: list = field(default_factory=list)
    waiting: list = field(default_factory=list)  # they already have an open invitation
    refused: list = field(default_factory=list)  # [(employee, why)]


def everyone_without_account(now):
    found = Everyone()
    links.close_stale(now)
    invited = set(links.open_links(kind=INVITATION).values_list("employee_id", flat=True))
    people = Employee.objects.filter(status=Employee.Status.ACTIVE, account__isnull=True).order_by(
        "last_name", "first_name", "pk"
    )
    for employee in people:
        eligibility = check_eligibility(employee)
        if not eligibility.ok:
            found.refused.append((employee, eligibility.message))
        elif employee.pk in invited:
            found.waiting.append(employee)
        else:
            found.to_invite.append(employee)
    return found


@dataclass
class Sent:
    count: int = 0
    left: int = 0  # not tried: over the limit per click, or the mail server failed
    failure: str = ""


def invite_many(actor, employees, *, now):
    """Invite each person, at most BATCH; stops at the first email the server refuses, so a mail
    server that is down doesn't fail a hundred times."""
    employees = list(employees)
    sent = Sent(left=len(employees))
    for employee in employees[:BATCH]:
        link = invite(actor, employee, now=now)
        sent.left -= 1
        if failure := mail_failure(link):
            sent.failure = failure
            break
        sent.count += 1
    return sent


def revoke(actor, link, *, now):
    return links.revoke(link, now=now, actor=actor)


def accept(link, password, *, now):
    """Use the link up — an invitation or a "Create your login" link (D-215) — and make the
    account: both or neither. Returns the user, or None when the link no longer works or the
    person may not have an account."""
    with transaction.atomic():
        if not links.use(link, now=now):
            return None
        user, refused = create_account(link.employee, password, via=link.kind)
        if refused:
            transaction.set_rollback(True)
            return None
    return user
