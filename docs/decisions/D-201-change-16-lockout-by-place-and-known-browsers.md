# D-201: Change 16 – lockout by place, and known browsers

- **Status:** Accepted
- **Area:** Login
- **From:** Change 16 – ready for real data, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

Five wrong passwords locked an account everywhere ([D-28](D-028-django-axes-locks-by-account-email.md)). So anyone could keep a colleague out by
typing their address five times, and guessing one password over many accounts wasn't slowed at
all. Counting by network address alone doesn't solve it: in an office everyone shares one.

## Decision

The rules are in `apps/directory/services/lockout.py`, used by django-axes through `LockoutHandler`. Over the
last 15 minutes:

| Counted | Limit | Locks |
|---|---|---|
| one account, from one network address | 5 | that account, from there |
| one network address, any account | `LOCKOUT_ADDRESS_LIMIT` (50) | the address |
| one account, from anywhere | `LOCKOUT_ACCOUNT_LIMIT` (50) | the account, for browsers it doesn't know |

**Known browsers.** A browser that has logged in to an account carries a signed cookie for 90
days and is judged only by its own five wrong passwords for that account. Nobody else's mistakes,
not even from the same office, keep a person out of the browser they use. A successful login
clears that person's own count, never the address's. Trying while locked doesn't prolong it.

**The address** comes from `client_address.py` only. `TRUSTED_PROXY_COUNT` (0) says how many
proxies of ours stand in front; with 0 `X-Forwarded-For` is ignored, because a client can write
anything into it. **It must be set behind a proxy**: otherwise everyone seems to have the proxy's
address. The app reports once in the console when it sees the header with 0. An IPv6 address
counts as its /64 network.

**HR** clears a lockout on the employee's page or in Admin → Access attempts, audited. The
package's own "Clean up expired attempts", which deleted without an audit row, is taken away.

## Consequences

- Changes [D-28](D-028-django-axes-locks-by-account-email.md). `axes.W006` is no longer silenced.
- **Checked by:** [T-10](../testing.md#t-10), [T-387](../testing.md#t-387), [T-388](../testing.md#t-388), [T-389](../testing.md#t-389), [T-390](../testing.md#t-390), [T-391](../testing.md#t-391), [T-395](../testing.md#t-395)
- **Cited in code:** [`apps/directory/services/lockout.py`](../../apps/directory/services/lockout.py), [`apps/directory/services/client_address.py`](../../apps/directory/services/client_address.py), [`apps/directory/admin_site.py`](../../apps/directory/admin_site.py), [`config/settings/base.py`](../../config/settings/base.py)
- **Related decisions:** [D-28](D-028-django-axes-locks-by-account-email.md), [D-87](D-087-d-26-ends-for-directory-data-only.md), [D-199](D-199-change-16-forgot-password-by-email.md)
