"""Settings pytest uses (pyproject.toml, D-173). The same as base.py, except that email
notifications are always off and always local, whatever .env says: a test that needs mail turns
it on with the mail_on fixture and reads Django's in-memory mailbox (D-175). pytest-django
creates its own test_ databases on the same PostgreSQL server, as the OWNER logins (D-208); each
unit and integration test then works with the APP login's rights (tests/conftest.py). The tests
set the few other values they depend on themselves."""

from datetime import time

from .base import *  # noqa: F403
from .base import env
from .databases import two_databases

DATABASES = two_databases(env, login="owner")[0]

NOTIFICATIONS_ENABLED = False
EMAIL_ALLOW_EXTERNAL = False
DEFAULT_FROM_EMAIL = "timesheets@yourcompany.com"
SITE_URL = "http://127.0.0.1:8000"
REMINDER_TIME = time(9, 0)
REMINDER_AUDIENCE = "unsubmitted"
PASSWORD_RESET_MIN_SECONDS = 0.0  # the tests of the wait itself set it (D-199)
# Many tests move the clock by days with one client: logins don't end by themselves here. The
# tests of that rule set the real 30 minutes and 12 hours (T-384 – T-386, D-200).
SESSION_IDLE_MINUTES = 60 * 24 * 365
SESSION_MAX_HOURS = 24 * 365
SESSION_COOKIE_AGE = SESSION_MAX_HOURS * 3600
