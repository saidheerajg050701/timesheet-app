# D-211: Change 18 – roles never come from a file

- **Status:** Accepted
- **Area:** Security
- **From:** Change 18 – import the company's employee file as it is (commit pending)
- **Recorded:** 2026-12-14

## Context

The employees file could set `is_admin` and `is_payroll`: whoever prepared a file decided who sees
every salary. The very first admin of an empty app was made that way, too.

## Decision

- **No file sets a role.** The import never reads or changes `is_admin` or `is_payroll`, on the
  page or from the terminal; such columns are ignored and named. Everyone imported is an
  employee; a manager is anyone with people reporting to them, as before.
- **Roles change only on the employee's Admin page**, by an HR admin, audited (D-87).
- **The first HR admin:** `createsuperuser` may make an active employee the first HR admin, only
  while the app has no active admin at all; audited with system actor `createsuperuser`. After
  that it refuses anyone who isn't an admin.
- **Who may import is one function,** `permissions.can_import(employee, kind)`: today HR admins,
  and pay also needs pay access (D-167). The owner wants a finer HR role later (for example,
  upload without seeing pay): that changes this function and lets the role through the Admin's
  door (`directory/admin_site.py`, `has_permission`); nothing else decides it.
- For now every HR team member is given the HR admin role in the app, so they can upload files
  (the owner's decision).

## Consequences

- The demo company gives its HR admins and payroll staff their roles itself, after importing
  its people.
- **Changes:** [D-23](D-023-createsuperuser-refuses-employees-whose-is-admin-is.md) (createsuperuser), [D-203](D-203-change-16-real-data-import.md) (the role columns).
- **Checked by:** [T-46](../testing.md#t-46), [T-53](../testing.md#t-53), [T-435](../testing.md#t-435), [T-436](../testing.md#t-436)
- **Cited in code:** [`apps/directory/services/importer.py`](../../apps/directory/services/importer.py), [`apps/directory/services/accounts.py`](../../apps/directory/services/accounts.py), [`apps/directory/services/permissions.py`](../../apps/directory/services/permissions.py), [`apps/directory/services/demo/people.py`](../../apps/directory/services/demo/people.py)
- **Related decisions:** [D-02](D-002-custom-usermanager-with-email-login.md), [D-23](D-023-createsuperuser-refuses-employees-whose-is-admin-is.md), [D-167](D-167-only-admins-see-or-change-pay.md), [D-210](D-210-change-18-the-company-file-as-it-is.md)
