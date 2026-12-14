"""One-time links sent by email (Change 16, D-197): the one place that makes, checks, uses and
ends them, for invitations, password resets and "Create your login" links (D-215) alike.

The secret in the link is 32 random bytes. Only its SHA-256 is stored, so nobody who reads the
database can use one. A link works once, until it expires, for the employee and the address it
was sent to. It ends when it is used or revoked, when a newer one replaces it, when it expires,
and when the person is no longer ACTIVE or has another address. Every one of these is audited.
"""

import hashlib
import secrets

from django.db import transaction
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import AccountLink, Employee

SYSTEM_ACTOR = "account_links"
ENTITY = {
    AccountLink.Kind.INVITATION: "Invitation",
    AccountLink.Kind.RESET: "PasswordReset",
    AccountLink.Kind.LOGIN: "LoginLink",
}
PENDING, USED, EXPIRED, REVOKED = "Pending", "Used", "Expired", "Revoked"


def hash_of(token):
    return hashlib.sha256(token.encode()).hexdigest()


def open_links(**filters):
    return AccountLink.objects.filter(
        used_at__isnull=True, revoked_at__isnull=True, expired_at__isnull=True, **filters
    )


def status_of(link, now=None):
    if link.used_at:
        return USED
    if link.revoked_at:
        return REVOKED
    if link.expired_at or link.expires_at <= (now or timezone.now()):
        return EXPIRED
    return PENDING


def end_reason(link, now):
    """Why an open link no longer works, or "" while it does."""
    if status_of(link, now) != PENDING:
        return status_of(link, now).lower()
    if link.employee.status != Employee.Status.ACTIVE:
        return "the person is inactive"
    if link.employee.email != link.email:
        return "the person's email address changed"
    return ""


def _audit(link, event, *, actor=None, at=None, **facts):
    who = {"actor": actor} if actor is not None else {"system_actor": SYSTEM_ACTOR}
    return record(
        AuditLog.Action.UPDATE,
        ENTITY[link.kind],
        link.employee.employee_code,
        after={"event": event, "link": link.pk, "email": link.email, **facts},
        at=at,
        **who,
    )


def issue(kind, employee, *, lifetime, now, created_by=None, system_actor=""):
    """(link, token): a new link, replacing the person's open one. The token exists only here
    and in the email; call inside the transaction that also queues the email."""
    with transaction.atomic():
        employee = Employee.objects.select_for_update(no_key=True).get(pk=employee.pk)
        close_stale(now, employee=employee)
        earlier = open_links(kind=kind, employee=employee).first()
        if earlier is not None:
            revoke(earlier, now=now, actor=created_by, reason="replaced by a new link")
        token = secrets.token_urlsafe(32)
        link = AccountLink.objects.create(
            kind=kind,
            employee=employee,
            email=employee.email,
            token_hash=hash_of(token),
            created_at=now,
            expires_at=now + lifetime,
            created_by=created_by,
        )
        record(
            AuditLog.Action.CREATE,
            ENTITY[kind],
            employee.employee_code,
            actor=created_by,
            system_actor=system_actor,
            after={
                "event": "sent",
                "link": link.pk,
                "email": link.email,
                "expires_at": link.expires_at,
                "again": earlier is not None,
            },
        )
    return link, token


def find_valid(kind, token_hash, now):
    """The open link with this hash, or None. Looking never uses a link up: mail programs open
    links by themselves."""
    link = (
        AccountLink.objects.select_related("employee")
        .filter(kind=kind, token_hash=token_hash or "-")
        .first()
    )
    return link if link is not None and not end_reason(link, now) else None


def use(link, *, now, **facts):
    """Use the link up, or return False when it no longer works (someone was quicker). Call
    inside the transaction that does what the link is for."""
    locked = (
        AccountLink.objects.select_for_update(of=("self",))
        .select_related("employee")
        .get(pk=link.pk)
    )
    if end_reason(locked, now):
        return False
    locked.used_at = now
    locked.save(update_fields=["used_at"])
    _audit(locked, "used", actor=locked.employee, **facts)
    return True


def revoke(link, *, now, actor=None, reason="revoked"):
    """End an open link; False when it had already ended."""
    ended = open_links(pk=link.pk).update(revoked_at=now)
    if ended:
        _audit(link, "revoked", actor=actor, reason=reason)
    return bool(ended)


def close_stale(now, *, employee=None):
    """Record the links that ended by themselves: expired (audited with the time they expired),
    or the person is inactive or has another address. Runs whenever links are made, used or
    listed; whether a link works never depends on it (end_reason)."""
    links = open_links().select_related("employee")
    if employee is not None:
        links = links.filter(employee=employee)
    for link in links:
        reason = end_reason(link, now)
        if reason == EXPIRED.lower():
            if open_links(pk=link.pk).update(expired_at=link.expires_at):
                _audit(link, "expired", expired_at=link.expires_at)
        elif reason:
            revoke(link, now=now, reason=reason)
