"""The network address a request came from (Change 16, D-201): the one place for it, used by the
login lockout and by the limit on "Forgot your password?".

Behind a proxy every request seems to come from the proxy. TRUSTED_PROXY_COUNT says how many
proxies of ours stand in front of the app; each appends the address it saw to X-Forwarded-For,
so the real client is that many places from the right. Anything further left was sent by the
client and can be made up. With 0 (the default) the header is ignored altogether.
"""

import ipaddress
import logging

from django.conf import settings

logger = logging.getLogger(__name__)
_warned = False


def _normal(text):
    """The address in its usual form; an IPv6 address as its /64 network, because one computer
    or household owns all of it. None when it isn't an address."""
    try:
        address = ipaddress.ip_address((text or "").strip())
    except ValueError:
        return None
    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ipaddress.ip_network((address, 64), strict=False).network_address)
    return str(address)


def client_address(request):
    global _warned
    direct = _normal(request.META.get("REMOTE_ADDR")) or "0.0.0.0"  # noqa: S104 - "unknown"
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    proxies = settings.TRUSTED_PROXY_COUNT
    if not proxies:
        if forwarded and not _warned:
            _warned = True
            logger.error(
                "Requests arrive with X-Forwarded-For but TRUSTED_PROXY_COUNT is 0: behind a "
                "proxy everyone seems to have the same address, and a login lockout by address "
                "would hit them all. Set TRUSTED_PROXY_COUNT (docs/handover.md)."
            )
        return direct
    chain = [part for part in forwarded.split(",") if part.strip()]
    if len(chain) < proxies:
        return direct  # it didn't come through our proxies
    return _normal(chain[-proxies]) or direct
