""" "Create your login" (Change 19, D-215): an employee whose company email is in the app creates
their own login. To prove the address is theirs, the app emails a one-time link to it.

The page answers the same whatever was typed and takes about the same time (link_requests.py,
counted with "Forgot your password?"). Who gets what, which the page never says:
- an ACTIVE employee at the company domain with no login yet: a link to choose a password
  (services/links.py: one hour, used once, only its hash stored);
- an ACTIVE employee who already has a login: an email saying so, with "Forgot your password?";
- anybody else (unknown, inactive or ended, another domain), or too many requests: no email.
Every request is audited; for an address of nobody only its fingerprint is kept.
"""

from datetime import timedelta

from django.db import transaction

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.models import AccountLink, Employee
from apps.directory.services import links
from apps.directory.services.invitations import email_problem
from apps.directory.services.link_requests import allowed, at_least_the_usual_time, fingerprint
from apps.directory.services.signup import company_domain, normalize_email

LOGIN = AccountLink.Kind.LOGIN
LIFETIME = timedelta(hours=1)
SYSTEM_ACTOR = "create_login"
ENTITY = "LoginRequest"
SENT, HAS_LOGIN, NO_EMAIL, TOO_MANY = "link sent", "already has a login", "no email", "too many"


def unavailable():
    """Why nobody can create a login here right now (email is off), or "": a login is never made
    without the link (D-215)."""
    return email_problem()


def outcome_for(email):
    """(what happens, employee or None) for an address, before counting it."""
    employee = Employee.objects.filter(email=email).select_related("account").first()
    if employee is None or not email.endswith(company_domain()):
        return NO_EMAIL, None
    if employee.status != Employee.Status.ACTIVE:
        return NO_EMAIL, employee
    account = getattr(employee, "account", None)
    if account is not None:
        return (HAS_LOGIN if account.is_active else NO_EMAIL), employee
    return SENT, employee


def request_login(email, network, *, now):
    """Handle one request from the page. Returns what happened — for the tests and the audit;
    the page never shows it."""
    from apps.notifications.services import events

    email = normalize_email(email)
    with at_least_the_usual_time():
        if unavailable():
            return NO_EMAIL
        outcome, employee = outcome_for(email)
        with transaction.atomic():
            if not allowed(email, network, now):
                outcome = TOO_MANY
            elif outcome == SENT:
                link, token = links.issue(
                    LOGIN, employee, lifetime=LIFETIME, now=now, system_actor=SYSTEM_ACTOR
                )
                events.login_link_sent(link, token)
            elif outcome == HAS_LOGIN:
                events.already_has_login(employee, now)
            record(
                AuditLog.Action.CREATE,
                ENTITY,
                employee.employee_code if employee else "nobody",
                system_actor=SYSTEM_ACTOR,
                after={"outcome": outcome, **({} if employee else {"typed": fingerprint(email)})},
            )
        return outcome
