"""System checks for email (D-175): an external mail server is refused on this Mac
(notifications.E001) and REMINDER_AUDIENCE must be a known value (notifications.E002).

runserver and every management command run the checks first, so a wrong .env stops the app
before anything is sent.
"""

from django.conf import settings
from django.core.checks import Error, register

from apps.notifications.services.safety import transport_problem

AUDIENCES = ("unsubmitted", "all")


@register()
def mail_stays_on_this_mac(app_configs, **kwargs):
    problem = transport_problem()
    if problem is None:
        return []
    return [
        Error(
            problem,
            hint="For Mailpit: EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend, "
            "EMAIL_HOST=localhost, EMAIL_PORT=1025 in .env.",
            id="notifications.E001",
        )
    ]


@register()
def reminder_audience_is_known(app_configs, **kwargs):
    if settings.REMINDER_AUDIENCE in AUDIENCES:
        return []
    return [
        Error(
            f"REMINDER_AUDIENCE is {settings.REMINDER_AUDIENCE!r}; use unsubmitted or all.",
            id="notifications.E002",
        )
    ]
