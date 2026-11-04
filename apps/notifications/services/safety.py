"""The two mail-safety rules (D-175).

1. Only addresses ending in COMPANY_EMAIL_DOMAIN are emailed, and only to ACTIVE employees.
2. While EMAIL_LOCAL_ONLY is on (local and test settings), mail may go only to the Terminal,
   Django's test mailbox, a file, nowhere, or an SMTP server on this Mac (Mailpit) — never to a
   mail server elsewhere, unless EMAIL_ALLOW_EXTERNAL=True. The demo addresses are fake, but
   their domain may exist on the internet. The rule is a system check (notifications.E001, which
   stops runserver) and is checked again before every send.
"""

from django.conf import settings

from apps.directory.models import Employee
from apps.directory.services.signup import company_domain

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
LOCAL_BACKENDS = {
    "django.core.mail.backends.console.EmailBackend",  # printed in the Terminal
    "django.core.mail.backends.locmem.EmailBackend",  # the tests' in-memory mailbox
    "django.core.mail.backends.filebased.EmailBackend",
    "django.core.mail.backends.dummy.EmailBackend",
}
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def recipient_problem(employee):
    """Why this person must not be emailed, or None."""
    if not employee.email.strip().lower().endswith(company_domain()):
        return f"Not a company address (only {company_domain()} is emailed)."
    if employee.status != Employee.Status.ACTIVE:
        return "Inactive employee."
    return None


def transport_problem():
    """Why the configured mail server is refused, or None."""
    if not settings.EMAIL_LOCAL_ONLY or settings.EMAIL_ALLOW_EXTERNAL:
        return None
    backend = settings.EMAIL_BACKEND
    if backend in LOCAL_BACKENDS:
        return None
    if backend == SMTP_BACKEND:
        host = (settings.EMAIL_HOST or "").strip().lower()
        if host in LOCAL_HOSTS:
            return None
        return (
            f"EMAIL_HOST {settings.EMAIL_HOST!r} is not this Mac. Only localhost or 127.0.0.1 "
            "(Mailpit) is allowed unless EMAIL_ALLOW_EXTERNAL=True."
        )
    return (
        f"EMAIL_BACKEND {backend!r} could send mail outside this Mac. Use the console or the "
        "smtp backend with EMAIL_HOST=localhost, or set EMAIL_ALLOW_EXTERNAL=True."
    )
