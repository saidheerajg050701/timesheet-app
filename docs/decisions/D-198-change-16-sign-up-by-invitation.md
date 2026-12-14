# D-198: Change 16 – sign-up by invitation only

- **Status:** Accepted
- **Area:** Login
- **From:** Change 16 – ready for real data, Part A (`50cbb00`)
- **Recorded:** 2026-12-10

## Context

Anyone who could reach the app and knew the address of an employee without an account could sign
up as that person, with that person's role. The readiness review called it the first thing to
close before real data.

## Decision

**Sign-up works only through an invitation** that an HR admin sent to the employee's own company
address (`apps/directory/services/invitations.py`). `/signup/` without one says to ask HR. The rules who may have
an account stay in `signup.py` (company domain, ACTIVE, no account yet) and are checked when the
invitation is sent and again when it is used. Existing accounts are untouched. The very first
admin's account is still made with `createsuperuser`.

- **HR admins only**, in the Admin: Send invitation on an employee or for selected ones; "Invite
  everyone without an account" with a preview of who gets one, who is already invited and who
  can't be (at most 100 a click; it stops at the first email the server refuses); the list
  **Invitations** with pending, used, expired and revoked ones, Send again (the old link ends)
  and Revoke. The Team member page shows HR admins who has no account yet.
- An invitation is an email: while email is off, or goes to a mail server the safety rule
  refuses, none is made and HR reads why. It holds the link and its expiry — no role, no pay.
- It expires after `INVITATION_DAYS` (7).

## Consequences

- Changes the open sign-up of version 1 (requirements, default 19) and the old messages "not in
  the company employee directory" are gone.
- **Checked by:** [T-01](../testing.md#t-01), [T-02](../testing.md#t-02), [T-03](../testing.md#t-03), [T-04](../testing.md#t-04), [T-05](../testing.md#t-05), [T-146](../testing.md#t-146), [T-376](../testing.md#t-376), [T-377](../testing.md#t-377), [T-378](../testing.md#t-378), [T-379](../testing.md#t-379), [T-380](../testing.md#t-380), [T-397](../testing.md#t-397), [T-399](../testing.md#t-399), [T-400](../testing.md#t-400)
- **Cited in code:** [`apps/directory/services/invitations.py`](../../apps/directory/services/invitations.py), [`apps/directory/services/signup.py`](../../apps/directory/services/signup.py), [`apps/directory/admin.py`](../../apps/directory/admin.py), [`apps/directory/views.py`](../../apps/directory/views.py), [`apps/analytics/views/team.py`](../../apps/analytics/views/team.py)
- **Related decisions:** [D-197](D-197-change-16-one-time-links-by-email.md), [D-02](D-002-custom-usermanager-with-email-login.md), [D-87](D-087-d-26-ends-for-directory-data-only.md)

## Changed by Change 19

[D-215](D-215-change-19-create-your-own-login.md): employees also create their own login with a link sent to their company email; invitations stay as an extra option.
