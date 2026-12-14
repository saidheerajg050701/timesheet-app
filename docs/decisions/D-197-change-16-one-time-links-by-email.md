# D-197: Change 16 – one-time links by email

- **Status:** Accepted
- **Area:** Login
- **From:** Change 16 – ready for real data, Part A (`50cbb00`)
- **Recorded:** 2026-12-10

## Context

Invitations ([D-198](D-198-change-16-sign-up-by-invitation.md)) and password resets ([D-199](D-199-change-16-forgot-password-by-email.md)) both need a link that proves the person can read mail at
the company address. Whoever holds such a link can take the account, so it must be hard to
guess, short-lived, and useless to anyone who reads the database, a log or the email log.

## Decision

**One service, `apps/directory/services/links.py`, makes, checks, uses and ends every link**; the table is
`AccountLink`.

- The secret is 32 random bytes. Only its SHA-256 is stored. It exists in the email and, for a
  moment, in memory (it is handed to the email after the commit); never in the audit log, the
  email log or a server log (`logs.without_links` takes it out of request lines and errors).
- A link works **once**, until it expires, for its purpose, its employee and the address it was
  sent to. It ends when used, revoked or replaced by a newer one, and when the person is no
  longer ACTIVE or has another address. A person has at most one open link of each kind (a
  database constraint).
- **Opening it doesn't use it up**: mail programs open links by themselves. The address with the
  secret leads at once to a page whose address holds nothing; only setting the password uses
  the link, in the same transaction.
- Sent, used, revoked and expired are audited. Nothing runs when a link expires, so its expiry
  is recorded — with the time it expired — the next time links are made or listed
  (`close_stale`). Whether a link works never depends on that (`end_reason`).

## Consequences

- **Checked by:** [T-375](../testing.md#t-375), [T-379](../testing.md#t-379), [T-398](../testing.md#t-398)
- **Cited in code:** [`apps/directory/services/links.py`](../../apps/directory/services/links.py), [`apps/directory/models.py`](../../apps/directory/models.py), [`apps/directory/logs.py`](../../apps/directory/logs.py), [`apps/directory/views.py`](../../apps/directory/views.py)
- **Related decisions:** [D-175](D-175-change-13-email-notifications-local-only.md), [D-195](D-195-refactor-r4c-server-errors-are-logged-without-data.md)

## Changed by Change 19

[D-215](D-215-change-19-create-your-own-login.md): a third kind of link, LOGIN ("Create your login"), through the same code.
