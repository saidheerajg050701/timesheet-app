"""Asking for a link by email — "Forgot your password?" (D-199) and "Create your login" (D-215):
counted together and answered alike.

Both pages answer the same for every address, whether or not anyone has it, and take about the
same time. The requests are counted per address typed and per network address, the two pages
together: at most PER_ADDRESS link emails an hour to one address, and PER_NETWORK requests an
hour from one network address. The address is kept only as a keyed fingerprint.
"""

import time
from contextlib import contextmanager
from datetime import timedelta

from django.conf import settings
from django.utils.crypto import salted_hmac

from apps.directory.models import ResetRequest

WINDOW = timedelta(hours=1)
KEEP = timedelta(days=1)  # older requests are removed: they are only for counting
PER_ADDRESS, PER_NETWORK = 3, 10  # requests an hour, both pages together


def fingerprint(email):
    """A keyed hash of an address: the same address gives the same text, and nobody can turn it
    back into the address."""
    return salted_hmac("reset-request", email, algorithm="sha256").hexdigest()


def allowed(email, network, now):
    """Count this request; False when the address or the network had too many this hour. A
    refused request isn't counted, so nobody can keep someone else out for longer."""
    ResetRequest.objects.filter(created_at__lt=now - KEEP).delete()
    recent = ResetRequest.objects.filter(created_at__gt=now - WINDOW)
    hashed = fingerprint(email)
    if recent.filter(address_hash=hashed).count() >= PER_ADDRESS:
        return False
    if recent.filter(network=network).count() >= PER_NETWORK:
        return False
    ResetRequest.objects.create(address_hash=hashed, network=network, created_at=now)
    return True


@contextmanager
def at_least_the_usual_time():
    """Sending an email takes longer than not sending one: every answer takes at least
    PASSWORD_RESET_MIN_SECONDS, so the time doesn't tell whether the address exists."""
    started = time.monotonic()
    try:
        yield
    finally:
        time.sleep(max(0.0, settings.PASSWORD_RESET_MIN_SECONDS - (time.monotonic() - started)))
