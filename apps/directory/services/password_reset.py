""" "Forgot your password?" by email (Change 16, D-199).

The page answers the same for every address, whether or not anyone has it, and takes about the
same time. Only an ACTIVE employee at the company domain who has an account gets an email, with
a link from services/links.py. Requests are counted with "Create your login" (link_requests.py).
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import AccountLink
from apps.directory.services import links, lockout
from apps.directory.services.invitations import email_problem
from apps.directory.services.link_requests import allowed, at_least_the_usual_time
from apps.directory.services.signup import company_domain, normalize_email

RESET = AccountLink.Kind.RESET
SYSTEM_ACTOR = "forgot_password"


def account_for(email):
    """The account a reset email may go to, or None."""
    user = get_user_model().objects.select_related("employee").filter(email=email).first()
    if user is None or not user.is_active or not email.endswith(company_domain()):
        return None
    return user if user.employee.status == user.employee.Status.ACTIVE else None


def request_reset(email, network, *, now):
    """Send a reset link when there is someone to send it to. Returns True when an email was
    queued — for the tests; the page never shows it."""
    from apps.notifications.services import events

    email = normalize_email(email)
    with at_least_the_usual_time():
        if email_problem() or not allowed(email, network, now):
            return False
        user = account_for(email)
        if user is None:
            return False
        with transaction.atomic():
            link, token = links.issue(
                RESET,
                user.employee,
                lifetime=timedelta(minutes=settings.PASSWORD_RESET_MINUTES),
                now=now,
                system_actor=SYSTEM_ACTOR,
            )
            events.password_reset_requested(link, token)
        return True


def set_password(link, password, *, now):
    """Use the link up and store the new password: both or neither. Every login this person has
    anywhere ends with it (Django ties a login to the password), their lockout is cleared and a
    pending "choose a new password" is done. False when the link no longer works."""
    with transaction.atomic():
        if not links.use(link, now=now):
            return False
        user = get_user_model().objects.select_for_update().get(employee=link.employee)
        user.set_password(password)
        user.must_change_password = False
        user.save(update_fields=["password", "must_change_password"])
        record(
            AuditLog.Action.UPDATE,
            "User",
            user.email,
            actor=link.employee,
            after={
                "changed": ["password"],
                "via": "reset link",
                "lockout_cleared": lockout.forget_failures(user.email),
            },
        )
    return True
