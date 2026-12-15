# D-224: Change 21 – employees add a missing task from the week grid

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 21 – employees add a missing task (commit `199aaee`)
- **Recorded:** 2026-12-15

## Context

A task someone works on (for example Data migration) may not be in the list of the project they
book. The team leader decided that while entering a timesheet the employee can add it: with its code
if they know it, or as "Other – task not in the list" with a name and an optional description — the
same way as a missing project ([D-218](D-218-change-20-add-a-missing-project.md)), reusing its pieces.

## Decision

- **In every week grid** (the employee's own week, a manager's Edit directly and the Approvals edit),
  the **Task** picker of "+ Add row" and ⋮ Change row is now a **search box** — the same component as
  the Project box (one script, `projects/search_box.js`, made general for both). It lists the chosen
  project's allowed, active tasks, found by code or name (all of them when nothing is typed), then
  **"Not in the list?"**:
  - **"Use <task> on this project"** when the typed text is the code of an active task the project
    doesn't allow yet;
  - **"Add task with code X"** when the typed text is a valid code no task has (`codes.TASKS`);
  - **"Other – task not in the list"**, always.
- Choosing to add opens the shared small form below the box (`GET /projects/tasks/add/`): **Name**
  (required, at most 80 characters) and **Description** (optional, at most 500); the code is shown,
  or "Code pending". Its fields have no `name`: they are never posted with the week.
- **No duplicates** (`added_tasks.add_task`): a code another task has — however written — never adds
  a second one; the answer offers that task, or says it is closed. Otherwise the active tasks with a
  **similar name** are offered first (`adding.similar`, the rule projects use: the same words in any
  order, one name inside the other, or nearly the same spelling); the person uses one, or adds theirs
  anyway.
- **The new task** is active at once and allowed **on that project only**, so colleagues booking that
  project see it; it is **not standard** ([D-223](D-223-change-21-the-companys-task-codes.md)); it
  records who added it (whoever is logged in), when and on which project (`Task.added_by`,
  `added_at`, `added_on`); it is last in the lists. The dialog picks it; the week is saved only when
  the person saves it.
- **Using an existing task on the project** (the owner's choice; `added_tasks.use_task`): it is
  allowed on that project at once, audited on the project (UPDATE row, actor: the person,
  `task_allowed`), and HR is told. A task the project already allows is just picked.
- **Daily limit** `TASK_ADDS_PER_DAY`: new tasks one person may add per day in the company's time
  zone; **empty or 0 = no limit (the default)** — the shared rule of `adding.py`. Using an existing
  task is never limited.
- **Audited:** a CREATE row for the task (actor: the person; the code or none, name, description,
  project, from which grid).
- **HR is told** (`NOTIFY_HR_OF_NEW_TASKS`, on by default): every other active HR admin with a login
  gets "New task to review: <name>" — or "Task now allowed on <project>: <task>" — with who, from
  which grid, the code or Code pending, the name and description, the project and a link. No pay.
  Through `apps/notifications` like every email ([D-175](D-175-change-13-email-notifications-local-only.md)):
  built from the audit row after the commit, once per key (kind `TASK_ADDED`).
- **Who may add:** `permissions.can_add_task` — today every active employee entering a timesheet;
  the project must be active and not merged. Addresses: `GET /projects/tasks/` (the list),
  `GET/POST /projects/tasks/add/` (the form; add, or `use=<task id>`); a problem answers 400 with the
  message as text.
- It needs JavaScript (as "+ Add row" does); Save draft and Submit keep working without it. While a
  new project is being typed the Task box keeps its task; a chosen project that doesn't allow it
  empties it ("Choose a task.").

## Consequences

- **Checked by:** [T-468](../testing.md#t-468), [T-469](../testing.md#t-469), [T-470](../testing.md#t-470), [T-471](../testing.md#t-471), [T-472](../testing.md#t-472), [T-478](../testing.md#t-478), [T-479](../testing.md#t-479), [T-236](../testing.md#t-236), [T-243](../testing.md#t-243)
- **Cited in code:** [`apps/projects/services/added_tasks.py`](../../apps/projects/services/added_tasks.py), [`apps/projects/services/adding.py`](../../apps/projects/services/adding.py), [`apps/projects/views.py`](../../apps/projects/views.py), [`apps/projects/static/projects/search_box.js`](../../apps/projects/static/projects/search_box.js), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js), [`apps/notifications/services/messages.py`](../../apps/notifications/services/messages.py), [`apps/directory/services/permissions.py`](../../apps/directory/services/permissions.py)
- **Related decisions:** follows [D-218](D-218-change-20-add-a-missing-project.md); changes [D-152](D-152-grid-rows-per-category-project-task.md) (the Task picker); [D-223](D-223-change-21-the-companys-task-codes.md), [D-225](D-225-change-21-hr-reviews-and-merges-tasks.md), [D-175](D-175-change-13-email-notifications-local-only.md)
