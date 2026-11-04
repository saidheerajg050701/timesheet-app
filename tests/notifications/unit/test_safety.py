"""The two mail-safety rules and their system checks (D-175)."""

import pytest

from apps.notifications.checks import mail_stays_on_this_mac, reminder_audience_is_known
from apps.notifications.services.safety import recipient_problem, transport_problem
from tests.factories import EmployeeFactory

SMTP = "django.core.mail.backends.smtp.EmailBackend"


@pytest.mark.django_db
def test_only_active_company_addresses_are_emailed(settings):
    """T-271: only addresses ending in COMPANY_EMAIL_DOMAIN, of ACTIVE employees, are emailed —
    any other address or an inactive employee is skipped (D-175)."""
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"
    assert recipient_problem(EmployeeFactory(email="sara@yourcompany.com")) is None
    assert recipient_problem(EmployeeFactory(email="Sara.Ng@YourCompany.com")) is None
    outsider = EmployeeFactory(email="sara@gmail.com")
    assert "Not a company address" in recipient_problem(outsider)
    lookalike = EmployeeFactory(email="sara@yourcompany.com.evil.example")
    assert "Not a company address" in recipient_problem(lookalike)
    gone = EmployeeFactory(email="gone@yourcompany.com", status="INACTIVE")
    assert recipient_problem(gone) == "Inactive employee."


def test_mail_never_leaves_this_mac(settings):
    """T-272: while EMAIL_LOCAL_ONLY is on, only the console, test, file and dummy backends and
    SMTP to localhost/127.0.0.1 (Mailpit) are allowed; any other mail server or backend is
    refused — at send time and by system check notifications.E001, which stops runserver —
    unless EMAIL_ALLOW_EXTERNAL=True; REMINDER_AUDIENCE must be unsubmitted or all (E002)."""
    settings.EMAIL_LOCAL_ONLY, settings.EMAIL_ALLOW_EXTERNAL = True, False
    for backend in ("console", "locmem", "filebased", "dummy"):
        settings.EMAIL_BACKEND = f"django.core.mail.backends.{backend}.EmailBackend"
        assert transport_problem() is None and mail_stays_on_this_mac(None) == []
    settings.EMAIL_BACKEND = SMTP
    for host in ("localhost", "127.0.0.1", " LocalHost "):
        settings.EMAIL_HOST = host
        assert transport_problem() is None
    settings.EMAIL_HOST = "smtp.gmail.com"
    assert "is not this Mac" in transport_problem()
    [error] = mail_stays_on_this_mac(None)
    assert error.id == "notifications.E001" and "EMAIL_HOST=localhost" in error.hint
    settings.EMAIL_BACKEND = "anymail.backends.sendgrid.EmailBackend"
    assert "could send mail outside this Mac" in transport_problem()

    settings.EMAIL_ALLOW_EXTERNAL = True  # the owner's explicit choice
    assert transport_problem() is None and mail_stays_on_this_mac(None) == []
    settings.EMAIL_ALLOW_EXTERNAL, settings.EMAIL_LOCAL_ONLY = False, False  # production.py
    assert transport_problem() is None

    assert reminder_audience_is_known(None) == []
    settings.REMINDER_AUDIENCE = "everyone"
    [error] = reminder_audience_is_known(None)
    assert error.id == "notifications.E002"
