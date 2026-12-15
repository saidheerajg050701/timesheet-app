# D-216: Change 19 – HR hears of every new login with a role

- **Status:** Accepted
- **Area:** Login
- **From:** Change 19 – employees create their own login (commit `9cb59ab`)
- **Recorded:** 2026-12-14

## Context

Now that people create their own logins ([D-215](D-215-change-19-create-your-own-login.md)), a login with the HR admin or payroll role
— which sees pay or payroll — can appear without HR doing anything.

## Decision

- When a login is made for someone with the **HR admin or payroll** role — by a "Create your
  login" link or by an invitation — **every other active HR admin with a login** gets an email:
  the person, their code, the role, when and how, and "if you didn't expect this, deactivate them
  or take the role away". No pay, no link secret (`messages.role_login_emails`, kind
  ROLE_LOGIN). The login's audit row lists the roles.
- Built after the commit, once per HR admin, through `apps/notifications` with its safety rules
  ([D-175](D-175-change-13-email-notifications-local-only.md)). The very first admin, made by `createsuperuser`, has nobody to tell.

## Consequences

- **Checked by:** [T-449](../testing.md#t-449)
- **Cited in code:** [`apps/directory/services/signup.py`](../../apps/directory/services/signup.py), [`apps/notifications/services/messages.py`](../../apps/notifications/services/messages.py), [`apps/notifications/services/events.py`](../../apps/notifications/services/events.py)
- **Related decisions:** [D-167](D-167-only-admins-see-or-change-pay.md), [D-211](D-211-change-18-roles-never-from-a-file.md), [D-215](D-215-change-19-create-your-own-login.md)
