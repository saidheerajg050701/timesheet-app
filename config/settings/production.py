"""A skeleton for a future server (D-173). NOT used yet: nothing points at it. To use it later
set DJANGO_SETTINGS_MODULE=config.settings.production plus, in the environment:
DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DATABASE_URL and PAYROLL_DATABASE_URL (the app
logins, e.g. postgres://user:password@host:5432/timesheet) and, only where migrations run,
DATABASE_OWNER_URL and PAYROLL_DATABASE_OWNER_URL (the owners). base.py reads them (D-206,
D-208); here they are required and the four logins must be four different users."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

# Never docker.env.example's local databases on a server (D-206).
if DATABASES_FROM_EXAMPLE:  # noqa: F405
    raise ImproperlyConfigured("Set DATABASE_URL and PAYROLL_DATABASE_URL for production.")

# Each database has an owner and an app login, and neither database's logins open the other
# (D-205, D-208). Migrations run with TIMESHEET_DB_LOGIN=owner and the two owner addresses.
_users = [*DATABASE_APP_USERS.values(), *DATABASE_OWNERS.values()]  # noqa: F405
if len(set(_users)) != len(_users):
    raise ImproperlyConfigured(
        "Give each database an owner and an app login of its own: four different database "
        'users (docs/runbooks/backup-restore.md, "On a company server").'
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
