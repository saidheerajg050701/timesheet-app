"""Settings pytest uses (pyproject.toml, D-173). The same as base.py, except that email
notifications are always off and always local, whatever .env says: a test that needs mail turns
it on with the mail_on fixture and reads Django's in-memory mailbox (D-175). The test databases
are separate in-memory/test SQLite files created by pytest-django, and the tests set the few
other values they depend on themselves (tests/conftest.py)."""

from datetime import time

from .base import *  # noqa: F403

NOTIFICATIONS_ENABLED = False
EMAIL_ALLOW_EXTERNAL = False
DEFAULT_FROM_EMAIL = "timesheets@yourcompany.com"
SITE_URL = "http://127.0.0.1:8000"
REMINDER_TIME = time(9, 0)
REMINDER_AUDIENCE = "unsubmitted"
