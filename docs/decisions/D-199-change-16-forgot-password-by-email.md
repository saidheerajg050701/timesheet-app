# D-199: Change 16 – forgot password by email

- **Status:** Accepted
- **Area:** Login
- **From:** Change 16 – ready for real data, Part A (`50cbb00`)
- **Recorded:** 2026-12-10

## Context

Only HR could help someone who forgot their password. For a whole company people need to help
themselves, without the page telling a stranger who has an account.

## Decision

"Forgot your password?" (`apps/directory/services/password_reset.py`) sends a one-time link, good for
`PASSWORD_RESET_MINUTES` (60).

- **The same answer for every address**, and each answer takes at least one second, so sending an
  email doesn't show in the time. An email goes only to an ACTIVE employee at the company domain
  who has an account.
- **Limits per hour:** 3 requests for one address, 10 from one network address, counted for
  addresses nobody has, too. The address typed is stored only as a keyed hash, for a day. A
  request over the limit isn't counted and gets the same answer.
- A new password ends every other login of that person (Django ties a login to the password),
  clears their lockout ([D-201](D-201-change-16-lockout-by-place-and-known-browsers.md)) and a pending forced change ([D-91](D-091-password-reset-by-hr.md)). They then log in with it.
- With email off the page says to ask HR. HR's own reset stays as it is.

## Consequences

- If the mail server takes longer than a second, the time could still hint at an existing address;
  moving email to a background queue (handover, "NOT DONE") removes that.
- **Checked by:** [T-381](../testing.md#t-381), [T-382](../testing.md#t-382), [T-383](../testing.md#t-383), [T-392](../testing.md#t-392)
- **Cited in code:** [`apps/directory/services/password_reset.py`](../../apps/directory/services/password_reset.py), [`apps/directory/views.py`](../../apps/directory/views.py), [`config/settings/base.py`](../../config/settings/base.py)
- **Related decisions:** [D-197](D-197-change-16-one-time-links-by-email.md), [D-91](D-091-password-reset-by-hr.md)

## Changed by Change 19

[D-215](D-215-change-19-create-your-own-login.md): its request count is shared with "Create your login" (link_requests.py).
