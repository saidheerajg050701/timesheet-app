"""When a login ends by itself (Change 16, D-200): after SESSION_IDLE_MINUTES without activity,
and SESSION_MAX_HOURS after logging in, whatever happens first.

The server decides, on every request (middleware.SessionTimeoutMiddleware). static/js/session.js
only warns in time and tells the server about typing that needs no request of its own.
"""

from dataclasses import dataclass
from datetime import datetime

from django.conf import settings

STARTED, SEEN = "login_started_at", "last_active_at"
STORE_EVERY = 30  # seconds: not every request writes to the database
IDLE, LIMIT = "idle", "limit"
QUIET_HEADER = "X-Not-Activity"  # a request the page makes by itself, not the person

# Why the login ended, for the login page (a short-lived cookie: the login itself is gone).
ENDED_COOKIE, ENDED_AGE = "ts_ended", 300


@dataclass(frozen=True)
class Left:
    """Seconds until the login ends: without activity, and at most."""

    idle: int
    limit: int

    @property
    def ended(self):
        if self.limit <= 0:
            return LIMIT
        return IDLE if self.idle <= 0 else ""


def ended_message(reason):
    if reason == IDLE:
        minutes = settings.SESSION_IDLE_MINUTES
        return f"You were logged out after {minutes} minutes without activity."
    if reason == LIMIT:
        return f"You were logged out: a login lasts at most {settings.SESSION_MAX_HOURS} hours."
    return ""


def warn_seconds():
    """How long before the end js/session.js warns: two minutes (half of a very short time)."""
    return min(120, settings.SESSION_IDLE_MINUTES * 30)


def begin(session, now):
    session[STARTED] = session[SEEN] = now.isoformat()


def left(session, now):
    """How long this login still lasts. One from before this rule starts counting now."""
    if STARTED not in session or SEEN not in session:
        begin(session, now)
    started, seen = (datetime.fromisoformat(session[key]) for key in (STARTED, SEEN))
    return Left(
        idle=int(settings.SESSION_IDLE_MINUTES * 60 - (now - seen).total_seconds()),
        limit=int(settings.SESSION_MAX_HOURS * 3600 - (now - started).total_seconds()),
    )


def active(session, now):
    """The person did something."""
    seen = datetime.fromisoformat(session[SEEN])
    if (now - seen).total_seconds() >= STORE_EVERY:
        session[SEEN] = now.isoformat()
