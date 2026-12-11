# D-202: Change 16 – who viewed pay is recorded

- **Status:** Accepted
- **Area:** Audit
- **From:** Change 16 – ready for real data, Part B (commit pending)
- **Recorded:** 2026-12-10

## Context

Changes to pay and downloads of costs were audited; looking was not. With real salaries in the
app the company must be able to answer "who has seen this person's pay, and when?".

## Decision

**One row per page opened or file downloaded** that shows a salary, an hourly rate, a cost or
payroll hours, written by `apps/audit/services/pay_views.py: record_view` and nothing else. The
table is `PayView`.

| Recorded | Whose data the row names |
|---|---|
| Admin: an employee's page (it shows the current pay), their Pay page, the audit row of a pay change | the employee |
| Admin: Pay CSV export; pay import preview | everyone; the number of rows in the file |
| Project budget: page, Excel, CSV | own team, direct reports, one manager's group, or everyone; the projects and dates chosen |
| Payroll: a register page, its two CSVs, all registers, an export batch, pending approvals as CSV | everyone; the pay period, the filters used |
| Admin: Payroll weeks, the list and one record | everyone, or the employee and week |

Not recorded: the Payroll list, Pending approvals and Corrections pages (totals and names), and
looking at the record itself.

- **No trace, no view.** The row is written after the permission check and before anything is
  sent. If it can't be written the request fails and nothing is shown. Someone who is refused
  (403) has seen nothing and leaves no row.
- **Never an amount**, only who, when, what and whose.
- **Append-only:** the model refuses change and deletion, one by one and in bulk, like payroll and
  pay records. It is read by HR admins only, in Admin → Audit → Pay views. (Someone with
  direct access to the database can still change it, as everything else there.)
- The EXPORT audit rows of downloads stay as they are.

## Consequences

- Every new page or file that shows pay, a rate, a cost or payroll hours calls `record_view`.
  T-402 walks every address as HR, a manager and payroll and fails when one shows the test
  salary or rate without leaving a row, or when a new payroll, pay or budget address isn't
  classified.
- The table grows with use and nothing removes rows: how long to keep them is part of the
  company's retention rules (handover, "Before real data").
- **Checked by:** [T-401](../testing.md#t-401), [T-402](../testing.md#t-402), [T-403](../testing.md#t-403), [T-404](../testing.md#t-404), [T-405](../testing.md#t-405), [T-406](../testing.md#t-406)
- **Cited in code:** [`apps/audit/services/pay_views.py`](../../apps/audit/services/pay_views.py), [`apps/audit/models.py`](../../apps/audit/models.py), [`apps/audit/admin.py`](../../apps/audit/admin.py), [`apps/compensation/admin.py`](../../apps/compensation/admin.py), [`apps/directory/admin.py`](../../apps/directory/admin.py), [`apps/reports/services/cost_files.py`](../../apps/reports/services/cost_files.py), [`apps/payroll/views.py`](../../apps/payroll/views.py), [`apps/payroll/admin.py`](../../apps/payroll/admin.py)
- **Related decisions:** [D-167](D-167-only-admins-see-or-change-pay.md), [D-170](D-170-reports-project-budget-who-sees-what.md), [D-135](D-135-finalize-export-mark-as-paid-downloads.md)
