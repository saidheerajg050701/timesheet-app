# D-230: Change 22 – the tasks file

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

Change 21 gave tasks the company's own codes ([D-223](D-223-change-21-the-companys-task-codes.md)),
but tasks could only be added in Admin or from a week grid.

## Decision

- **Columns:** `name` (required, up to 80), `code` (optional; empty = Code pending),
  `description` (up to 500), `standard`, `active` (`apps/projects/services/task_import.py`).
- **The rules of the projects file** ([D-221](D-221-change-20-project-import-takes-the-companys-codes.md)),
  shared in one place (`file_lookup.Lookup`, which the projects file now uses too, its messages
  unchanged): a code — normalized and format-checked by `codes.TASKS` — updates its task; a new
  code adds a task or gives the code to the one Code pending task of that name; a line without a
  code finds the task by name or adds one with Code pending; a name or code twice in a file, a
  name of a task with another code, two Code pending tasks of one name are refused. Merged tasks
  are never found.
- **Flags:** empty = true for a new task (like Admin → Add task), unchanged for one that exists.
  `standard` is the Admin checkbox: new projects start with the task; putting it on every existing
  project stays HR's "Make available on all projects" ([D-225](D-225-change-21-hr-reviews-and-merges-tasks.md)).
- Saved through `project_admin.save_task` (audited as in Admin); a new task goes last in the lists
  (`tasks.next_sort_order`, shared with a task added from a week grid).
- The template `data/import-templates/tasks.csv` and the runbook's table say the same (T-415).

## Consequences

- **Checked by:** [T-483](../testing.md#t-483), [T-415](../testing.md#t-415), [T-412](../testing.md#t-412)
- **Cited in code:** [`apps/projects/services/task_import.py`](../../apps/projects/services/task_import.py), [`apps/projects/services/file_lookup.py`](../../apps/projects/services/file_lookup.py), [`apps/projects/services/project_import.py`](../../apps/projects/services/project_import.py), [`apps/projects/services/tasks.py`](../../apps/projects/services/tasks.py)
- **Related decisions:** [D-223](D-223-change-21-the-companys-task-codes.md), [D-221](D-221-change-20-project-import-takes-the-companys-codes.md), [D-203](D-203-change-16-real-data-import.md)
