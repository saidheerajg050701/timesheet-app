# D-207: Change 17 – pay lives in the payroll database

- **Status:** Accepted
- **Area:** Architecture
- **From:** Change 17 – PostgreSQL only, secured as in a company (commit pending)
- **Recorded:** 2026-12-14

## Context

Salaries, hourly rates and pay history ([D-166](D-166-employee-pay-is-history.md)) were in the main database, next to the
employees, and the audit row of every pay change held the amounts, too
([D-205](D-205-change-16-a-login-for-each-database.md)). Whoever held the main database's login could read every salary.

## Decision

**All pay is behind the payroll database's logins.**

- `PayRecord` (app `compensation`) is routed to the payroll database, table
  `compensation_payrecord`. Its people are kept **by number** (`employee_id`, `created_by_id`),
  as payroll records keep theirs: there are no links between the two databases. `pay.employee`
  and `pay.created_by` still work (read from the main database); queries that went through the
  link now read the people separately. Every page, permission, number, download and email is
  unchanged.
- **The audit row of a pay change** (main database) holds who, when, whose pay, the **pay record
  numbers** and "correction" — never an amount. Admin → Audit log reads the amounts from the
  payroll database and shows the row exactly as before, and that view is recorded in Pay views
  ([D-202](D-202-change-16-who-viewed-pay.md)). Rows written before Change 17 keep their amounts and are shown as they are.
- **One step across both databases** (`locks.both_databases`): the pay record and its audit row
  are written in two transactions opened together; an error before the end undoes both, and the
  import preview undoes both. PostgreSQL can't commit two databases at once: the main database
  commits first, so a pay change never exists without its audit row. Only a crash between the
  two commits can leave an audit row for a pay record that isn't there; the audit page then says
  "pay_record: missing".
- **Old pay in a main database is not moved.** Migration `directory 0006` removes the old table
  and **refuses while it holds pay**, naming what to do: demo data starts over with empty
  databases. Real pay existed nowhere (the owner chose this over a copy).
- Project budgets are not personal pay and stay in the main database.

## Consequences

- The payroll database's logins now protect salaries, rates and pay history; the main login reads
  none. The app needs both logins, so this protects against a leaked database password or a
  person given one database, not against someone who controls the app's server.
- `docs/handover.md` "Before real data" item 7 is done in the code.
- **Changes:** [D-205](D-205-change-16-a-login-for-each-database.md) ("salaries stay in the main database"), [D-166](D-166-employee-pay-is-history.md) (where pay is stored).
- **Checked by:** [T-59](../testing.md#t-59), [T-420](../testing.md#t-420), [T-423](../testing.md#t-423), [T-424](../testing.md#t-424), [T-425](../testing.md#t-425), [T-426](../testing.md#t-426)
- **Cited in code:** [`apps/compensation/models.py`](../../apps/compensation/models.py), [`apps/compensation/services/pay.py`](../../apps/compensation/services/pay.py), [`apps/payroll/routers.py`](../../apps/payroll/routers.py), [`apps/payroll/services/locks.py`](../../apps/payroll/services/locks.py), [`apps/directory/migrations/0006_pay_leaves_the_main_database.py`](../../apps/directory/migrations/0006_pay_leaves_the_main_database.py)
- **Related decisions:** [D-166](D-166-employee-pay-is-history.md), [D-202](D-202-change-16-who-viewed-pay.md), [D-205](D-205-change-16-a-login-for-each-database.md), [D-208](D-208-change-17-owner-and-app-logins.md)
