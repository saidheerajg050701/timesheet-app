"""When too many wrong passwords lock a login (Change 16, D-201; replaces the single rule of
D-28). django-axes keeps the records and stops the login; this module holds the rules.

Counted over the last 15 minutes (AXES_COOLOFF_TIME):

- one account from one network address: 5 wrong passwords lock that account from there;
- one network address, whatever the account: LOCKOUT_ADDRESS_LIMIT locks the address, which
  slows down guessing across many accounts;
- one account from anywhere: LOCKOUT_ACCOUNT_LIMIT locks the account for browsers that never
  logged in to it, which stops a guess spread over many addresses.

A **known browser** — one that has logged in to this account before, and shows it with a signed
cookie — is judged only by its own 5. So nobody else's wrong passwords, not even from the same
office address, keep a person out of the browser they always use.
"""

import secrets
from datetime import timedelta

from axes.handlers.database import AxesDatabaseHandler
from axes.models import AccessAttempt
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db.models import Sum

from apps.audit.models import AuditLog
from apps.audit.services.log import record

COOKIE, SALT = "ts_browser", "known-browser"
COOKIE_AGE = timedelta(days=90)
PEOPLE_PER_BROWSER = 10
MARK = "known browser "  # how a known browser's failures are told apart in axes' records


# --- known browsers ---------------------------------------------------------------------------


def _read_cookie(request):
    """(browser id, [account ids]) from the signed cookie; ("", []) without a good one."""
    try:
        data = signing.loads(
            request.COOKIES.get(COOKIE, ""), salt=SALT, max_age=COOKIE_AGE.total_seconds()
        )
        return str(data["id"]), [int(pk) for pk in data["people"]]
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return "", []


def known_browser(request, email):
    """This browser's id when it has logged in to the account before, else ""."""
    browser, people = _read_cookie(request)
    if not browser:
        return ""
    user = get_user_model().objects.filter(email=email).values_list("pk", flat=True).first()
    return browser if user in people else ""


def remember_browser(request, response, user):
    """After a login: this browser is now known for this account, for 90 days."""
    browser, people = _read_cookie(request)
    people = [user.pk, *(pk for pk in people if pk != user.pk)][:PEOPLE_PER_BROWSER]
    value = signing.dumps({"id": browser or secrets.token_hex(16), "people": people}, salt=SALT)
    response.set_cookie(
        COOKIE,
        value,
        max_age=COOKIE_AGE,
        httponly=True,
        samesite="Lax",
        secure=settings.SESSION_COOKIE_SECURE,
    )


# --- counting -----------------------------------------------------------------------------------


def _count(attempts):
    return attempts.aggregate(total=Sum("failures_since_start"))["total"] or 0


def locked(email, address, browser, *, now):
    """Is a login to `email` from here locked right now?"""
    recent = AccessAttempt.objects.filter(attempt_time__gt=now - settings.AXES_COOLOFF_TIME)
    if browser:
        own = recent.filter(username=email, user_agent__startswith=MARK + browser)
        return _count(own) >= settings.AXES_FAILURE_LIMIT
    others = recent.exclude(user_agent__startswith=MARK)
    return (
        _count(others.filter(username=email, ip_address=address)) >= settings.AXES_FAILURE_LIMIT
        or _count(others.filter(ip_address=address)) >= settings.LOCKOUT_ADDRESS_LIMIT
        or _count(others.filter(username=email)) >= settings.LOCKOUT_ACCOUNT_LIMIT
    )


def forget_failures(email):
    """Remove every recorded failure for the account; how many records that were."""
    return AccessAttempt.objects.filter(username=email).delete()[0]


class LockoutHandler(AxesDatabaseHandler):
    """django-axes with the rules above (AXES_HANDLER)."""

    def _who(self, request, credentials):
        from apps.directory.services.login import lockout_username

        email = lockout_username(request, credentials)
        if not hasattr(request, "known_browser"):
            request.known_browser = known_browser(request, email)
            if request.known_browser:  # its failures are recorded apart
                request.axes_user_agent = f"{MARK}{request.known_browser} {request.axes_user_agent}"
            elif request.axes_user_agent.lower().startswith(MARK):  # it only says so: it counts
                request.axes_user_agent = f"unproven {request.axes_user_agent}"
            request.axes_user_agent = request.axes_user_agent[:255]
        return email, request.known_browser

    def get_failures(self, request, credentials=None):
        email, browser = self._who(request, credentials)
        is_locked = locked(email, request.axes_ip_address, browser, now=request.axes_attempt_time)
        return settings.AXES_FAILURE_LIMIT if is_locked else 0

    def user_login_failed(self, sender, credentials, request=None, **kwargs):
        if request is not None:
            self._who(request, credentials)
        super().user_login_failed(sender, credentials, request, **kwargs)

    def filter_user_attempts(self, request, credentials=None):
        """The records a successful login clears: this person's own, from here. Never the
        address's other failures — one good login must not wipe out a round of guessing."""
        email, browser = self._who(request, credentials)
        own = AccessAttempt.objects.filter(username=email)
        if browser:
            return [own.filter(user_agent__startswith=MARK + browser)]
        here = own.filter(ip_address=request.axes_ip_address)
        return [here.exclude(user_agent__startswith=MARK)]


# --- HR -------------------------------------------------------------------------------------------


def has_failures(email, *, now):
    """Are there recent wrong passwords for the account (locked or not)?"""
    since = now - settings.AXES_COOLOFF_TIME
    return AccessAttempt.objects.filter(username=email, attempt_time__gt=since).exists()


def clear(actor, employee):
    """HR lets the person try again at once; audited. Returns how many records were removed."""
    removed = forget_failures(employee.email)
    if removed:
        _audit(actor, employee.email, {"lockout_cleared": removed})
    return removed


def clear_records(actor, attempts):
    """HR clears chosen records, e.g. all of one network address; audited."""
    attempts = list(attempts)
    for attempt in attempts:
        _audit(
            actor,
            attempt.username or "-",
            {"lockout_cleared": 1, "address": attempt.ip_address},
        )
        attempt.delete()
    return len(attempts)


def _audit(actor, email, after):
    return record(AuditLog.Action.UPDATE, "Lockout", email[:254], actor=actor, after=after)
