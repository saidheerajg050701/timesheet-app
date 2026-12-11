"""A skeleton for a future server (D-173). NOT used yet: nothing points at it. To use it later
set DJANGO_SETTINGS_MODULE=config.settings.production plus, in the environment:
DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DATABASE_URL and PAYROLL_DATABASE_URL
(e.g. postgres://user:password@host:5432/timesheet). The two PostgreSQL databases themselves
come from base.py, which reads those two addresses (D-188); here they are required."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

# Two PostgreSQL databases (base.py builds them from the two addresses): never the SQLite
# files on a server.
if "sqlite" in DATABASES["default"]["ENGINE"]:  # noqa: F405
    raise ImproperlyConfigured("Set DATABASE_URL and PAYROLL_DATABASE_URL for production.")

# The payroll database has a login of its own, which the main login can't replace (D-205).
if DATABASES["default"]["USER"] == DATABASES["payroll"]["USER"]:  # noqa: F405
    raise ImproperlyConfigured(
        "DATABASE_URL and PAYROLL_DATABASE_URL use the same database user. Give the payroll "
        "database its own user and password (docs/handover.md)."
    )

DEMO_ALLOWED = False  # the demo company is never built next to real data (D-204)

# HTTPS only (manage.py check --deploy, D-96)
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True

# A real mail server is expected here (EMAIL_HOST, EMAIL_PORT, …), so the "this Mac only" mail
# rule of local use is off (D-175).
EMAIL_LOCAL_ONLY = False

# Log to standard output, where a hosting service collects it. Never log pay (D-167).
# base.py already writes every server error to the console with its traceback and no data
# (D-195). Here the app's other messages (INFO and up) follow, in the same form.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"traceback": {"()": "apps.directory.logs.TracebackFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "traceback"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
