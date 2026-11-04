"""Are email notifications on right now? (D-175)

NOTIFICATIONS_ENABLED is the master switch. `suppressed()` turns email off for a block of code:
seed_demo, import_employees, sync_payroll and build_registers run inside it, so building or
repairing data never emails anyone.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings

_suppressed = ContextVar("notifications_suppressed", default=False)


def enabled():
    return bool(settings.NOTIFICATIONS_ENABLED) and not _suppressed.get()


@contextmanager
def suppressed():
    token = _suppressed.set(True)
    try:
        yield
    finally:
        _suppressed.reset(token)
