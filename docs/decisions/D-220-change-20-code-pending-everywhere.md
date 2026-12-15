# D-220: Change 20 – "Code pending" everywhere, never a made-up code

- **Status:** Accepted
- **Area:** Reports
- **From:** Change 20 – the company's project codes; employees add a missing project (commit `af58f6a`)
- **Recorded:** 2026-12-14

## Context

A project may now be without the company's code for a while ([D-218](D-218-change-20-add-a-missing-project.md)).
Every place that showed, sorted or looked up a project by its code must say so plainly and never mix
two such projects.

## Decision

- **One label rule** (`Project.code_label` / `codes.label`): the code, or **"Code pending"**. A project's
  name in one line (`str(project)`): "I-4711 Customer Portal", or "Office move (Code pending)"; in a
  message (`Project.reference`): "I-4711", or "Office move (Code pending)".
- **Shown as Code pending:** the week grid (row label and charge code), the **charge code** itself
  ([D-150](D-150-charge-code.md): "Code pending", with or without a task — never a made-up one),
  Reports → Project hours and Project budget (page, chart, Excel "I-code" column, CSV `project_code`
  and `charge_code`), the cost files, the dashboards' hours by project, the command palette, the change
  emails' rows ("Office move (Code pending) · DEV"), the week's audit snapshot (with
  `"code_pending": true`), Pay views and the rules' messages.
- **Never mixed:** what used the code as a key now uses the project's own id — the dashboards' totals,
  report filter links (`?project=<id>`; a link saved with a code still works), the report chips, the
  palette links.
- **Budgets** stay empty until HR sets one (no change).

## Consequences

- **Checked by:** [T-461](../testing.md#t-461), [T-463](../testing.md#t-463), [T-250](../testing.md#t-250)
- **Cited in code:** [`apps/projects/models.py`](../../apps/projects/models.py), [`apps/projects/services/tasks.py`](../../apps/projects/services/tasks.py), [`apps/reports/services/project_report/filters.py`](../../apps/reports/services/project_report/filters.py), [`apps/analytics/services/metrics.py`](../../apps/analytics/services/metrics.py), [`apps/timesheets/services/weeks.py`](../../apps/timesheets/services/weeks.py), [`apps/notifications/services/changes.py`](../../apps/notifications/services/changes.py)
- **Related decisions:** changes [D-150](D-150-charge-code.md); [D-217](D-217-change-20-the-companys-project-codes.md), [D-108](D-108-errors-on-the-right-cell.md), [D-202](D-202-change-16-who-viewed-pay.md)

## Changed by Change 21

[D-226](D-226-change-21-tasks-known-by-their-id.md): the same for tasks — "Code pending", never mixed, everything grouped by the task's id; messages about a Code pending project's row name it by project and task (`tasks.row_name`).
