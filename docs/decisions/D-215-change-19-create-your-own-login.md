# D-215: Change 19 – employees create their own login with their company email

- **Status:** Accepted
- **Area:** Login
- **From:** Change 19 – employees create their own login (commit `9cb59ab`)
- **Recorded:** 2026-12-14

## Context

A login was made only through an invitation HR emails ([D-198](D-198-change-16-sign-up-by-invitation.md)). The team leader decided: no
company SSO; anyone whose company email is in the employee data creates their own login, and
proves the address is theirs with a link sent to it.

## Decision

- **"Create your login"** on the login page (`/signup/` without a link) asks for the company
  email and answers **the same whatever was typed** — "If this address belongs to someone who
  works here, an email is on its way" — taking at least the same time
  (`link_requests.at_least_the_usual_time`).
- **Who gets what** (`services/self_signup.py`), never shown on the page: an ACTIVE employee at
  the company domain with no login gets a one-time link (`services/links.py`, kind LOGIN: one
  hour, used once, only its SHA-256 stored); an ACTIVE employee who already has a login gets an
  email saying so, with a link to "Forgot your password?" (no secret in it); anybody else — an
  unknown address, an inactive or ended employee, a disabled login, another domain — gets
  nothing.
- **The link** opens the password page an invitation opens (the same rules, the same
  `invitations.accept`); opening it never uses it up, only choosing the password does; then the
  person is logged in. Used, expired or replaced: "This link no longer works".
- **One count with "Forgot your password?"** (the owner's choice): at most 3 link requests an
  hour per address and 10 per network address, both pages together
  (`services/link_requests.py`); over the limit the same answer and no email.
- **Audited:** every request (`LoginRequest`: link sent / already has a login / no email / too
  many; for an address of nobody only a keyed fingerprint — the owner's choice), every link
  sent, replaced, used and expired (`LoginLink`), the login made (`User`, "via": login link).
- **Without email** (notifications off or not allowed) the page says creating a login is
  unavailable here and to contact HR; no login is ever made without a link.
- **HR invitations stay** as an extra option, with the same link code and password page.

## Consequences

- **Changes:** [D-198](D-198-change-16-sign-up-by-invitation.md) (a login is no longer only by invitation), [D-199](D-199-change-16-forgot-password-by-email.md) (its request count is shared).
- **Checked by:** [T-02](../testing.md#t-02), [T-146](../testing.md#t-146), [T-445](../testing.md#t-445), [T-446](../testing.md#t-446), [T-447](../testing.md#t-447), [T-448](../testing.md#t-448), [T-450](../testing.md#t-450), [T-451](../testing.md#t-451)
- **Cited in code:** [`apps/directory/services/self_signup.py`](../../apps/directory/services/self_signup.py), [`apps/directory/services/link_requests.py`](../../apps/directory/services/link_requests.py), [`apps/directory/services/links.py`](../../apps/directory/services/links.py), [`apps/directory/views.py`](../../apps/directory/views.py), [`templates/registration/create_login.html`](../../templates/registration/create_login.html)
- **Related decisions:** [D-175](D-175-change-13-email-notifications-local-only.md), [D-197](D-197-change-16-one-time-links-by-email.md), [D-198](D-198-change-16-sign-up-by-invitation.md), [D-199](D-199-change-16-forgot-password-by-email.md), [D-216](D-216-change-19-hr-hears-of-logins-with-a-role.md)
