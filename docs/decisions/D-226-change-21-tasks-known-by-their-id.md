# D-226: Change 21 – "Code pending" for tasks; tasks known by their id

- **Status:** Accepted
- **Area:** Grid
- **From:** Change 21 – employees add a missing task (commit `199aaee`)
- **Recorded:** 2026-12-15

## Context

The week grid, the reports and the dashboards knew a task by its **code**: grid rows were keyed
`PROJECT:<project id>:<task code>` ([D-152](D-152-grid-rows-per-category-project-task.md)), the form
posted the code, reports and dashboards grouped hours by code
([D-153](D-153-hours-by-task-and-by-charge-code.md)). A task without a code
([D-223](D-223-change-21-the-companys-task-codes.md)) would mix with "Task not recorded", show
"None", or crash a sort — and two such tasks would be one. As Change 20 did for projects
([D-220](D-220-change-20-code-pending-everywhere.md)), they now use the task's **id**.

## Decision

- **Labels** (`apps/projects/models.Task`): `code_label` — the code or "Code pending"; `str(task)` —
  "DEV Development" or "Data migration (Code pending)"; `reference` — "DEV" or "Data migration (Code
  pending)" (messages, column headings).
- **Charge code** (`tasks.charge_code`, [D-150](D-150-charge-code.md)): "Code pending" when the
  project **or** the task has no code — never a made-up one.
- **Messages about a row** (`tasks.row_name`, used by validation): the charge code when it is
  complete, otherwise the project's and the task's names ("I-4711 · Data migration (Code pending)",
  "Office move (Code pending) · DEV"), so two Code pending rows are never confused — this also makes
  Change 20's messages about a Code pending project clearer.
- **The grid by id:** row keys `PROJECT:<project id>:<task id>`, the posted `entry-N-task`, the cell
  and dialog ids, `task_choices` (`{project id: [[task id, label], …]}`) and `grid.js`. A week page
  drawn before this change, which posts a task's **code**, is still read (`tasks.task_reader`: a
  number is an id, other text a code), so nobody's typed week is lost.
- **Shown as Code pending, never mixed** — grouped by the task's id: Reports → Project hours (page,
  task columns named by `reference`, By task, Excel, CSV `task_code` and `charge_code`), project
  costs and the cost files, the dashboard's and Team page's "Hours by task" and "Hours by project +
  task" (a chart bar "Data migration (Code pending)"), the week's audit snapshot (with
  `"task_code_pending": true`), the change emails' rows, audit ids ("pending #<id>"), the merge
  preview and the import preview. "Task not recorded" stays its own line.

## Consequences

- **Checked by:** [T-475](../testing.md#t-475), [T-230](../testing.md#t-230), [T-231](../testing.md#t-231)
- **Cited in code:** [`apps/projects/models.py`](../../apps/projects/models.py), [`apps/projects/services/tasks.py`](../../apps/projects/services/tasks.py), [`apps/timesheets/forms.py`](../../apps/timesheets/forms.py), [`apps/timesheets/grid.py`](../../apps/timesheets/grid.py), [`apps/timesheets/services/grid_rows.py`](../../apps/timesheets/services/grid_rows.py), [`apps/timesheets/services/validation.py`](../../apps/timesheets/services/validation.py), [`apps/timesheets/services/weeks.py`](../../apps/timesheets/services/weeks.py), [`apps/reports/services/project_report/aggregate.py`](../../apps/reports/services/project_report/aggregate.py), [`apps/analytics/services/metrics.py`](../../apps/analytics/services/metrics.py)
- **Related decisions:** changes [D-150](D-150-charge-code.md), [D-152](D-152-grid-rows-per-category-project-task.md), [D-153](D-153-hours-by-task-and-by-charge-code.md) and [D-220](D-220-change-20-code-pending-everywhere.md); [D-223](D-223-change-21-the-companys-task-codes.md)
