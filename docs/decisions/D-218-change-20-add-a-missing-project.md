# D-218: Change 20 – employees add a missing project from the week grid

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 20 – the company's project codes; employees add a missing project (commit `af58f6a`)
- **Recorded:** 2026-12-14

## Context

A project someone works on may not be in the app yet. The team leader decided that while entering a
timesheet the employee can add it: with its code if they know it, plus its name; or, when they don't
know the code, as "Other" with a name and an optional description.

## Decision

- **In every week grid** (the employee's own week, a manager's Edit directly and the Approvals edit —
  the owner's choice) the search box of "+ Add row" and ⋮ Change row still finds projects by name or
  code ([D-157](D-157-project-search-box.md)), and its list ends with **"Not in the list?"**:
  - **"Add project with code X"** when the typed text is a valid code nobody has (`codes.looks_like_a_code`);
  - **"Other – project not in the list"**, always.
  Both are offered together. Reports' project search offers neither.
- Choosing one opens a small form under the box (`GET /projects/add/`): **Name** (required, at most
  120 characters) and **Description** (optional, at most 500); the code is shown, or "Code pending".
  Its fields have no `name`: they are never posted with the week. Enter in the name adds; it never
  submits the week.
- **No duplicates** (`added_projects.add_project`): a code another project has — however written —
  never adds a second one; the answer offers that project ("Use …"), or says it is closed. Otherwise
  the active projects with a **similar name** are offered first: the same words in any order, one
  name inside the other, or nearly the same spelling (`similar_projects`, plain Python, at most 5,
  most alike first, never a closed or merged one); the person uses one, or adds theirs anyway.
- **The new project** is active at once and **visible to everyone** in search; it allows the
  **standard task list** — every active task, the list Admin → Add project ticks
  ([D-149](D-149-allowed-tasks-per-project.md)); its budget stays empty; it records who added it and
  when (`Project.added_by`, `added_at`). The dialog picks it with its tasks (each project list
  carries the listed projects' tasks, so a project added since the page was drawn has them too); the
  week is saved only when the person saves it.
- **Daily limit** `PROJECT_ADDS_PER_DAY`: projects one person may add per day in the company's time
  zone; **empty or 0 = no limit (the default, the owner's choice)**, so the company can switch a limit
  on later without a code change. Over it, the list shows a note and the form refuses.
- **Audited:** a CREATE row for the project (actor: the person; the code or none, name, description,
  from which grid, the tasks).
- **HR is told** (`NOTIFY_HR_OF_NEW_PROJECTS`, on by default): every other active HR admin with a login gets
  "New project to review: <name>" — who, from which grid, the code or Code pending, the name and
  description, and a link to Projects to review. No pay. Through `apps/notifications` like every
  email ([D-175](D-175-change-13-email-notifications-local-only.md)): built from the audit row after
  the commit, once per key, only while notifications are on.
- **Who may add:** `permissions.can_add_project` — today every active employee entering a timesheet.
  `POST /projects/add/` answers the new project, or the projects to pick instead, or 400 with the
  problem as text.
- It needs JavaScript (as "+ Add row" does); Save draft and Submit keep working without it.

## Consequences

- **Checked by:** [T-453](../testing.md#t-453), [T-454](../testing.md#t-454), [T-455](../testing.md#t-455), [T-456](../testing.md#t-456), [T-457](../testing.md#t-457), [T-462](../testing.md#t-462), [T-463](../testing.md#t-463), [T-243](../testing.md#t-243)
- **Cited in code:** [`apps/projects/services/added_projects.py`](../../apps/projects/services/added_projects.py), [`apps/projects/views.py`](../../apps/projects/views.py), [`apps/projects/static/projects/search_box.js`](../../apps/projects/static/projects/search_box.js), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py), [`apps/notifications/services/messages.py`](../../apps/notifications/services/messages.py), [`apps/directory/services/permissions.py`](../../apps/directory/services/permissions.py)
- **Related decisions:** [D-217](D-217-change-20-the-companys-project-codes.md), [D-219](D-219-change-20-hr-reviews-and-merges-projects.md), [D-157](D-157-project-search-box.md), [D-149](D-149-allowed-tasks-per-project.md), [D-175](D-175-change-13-email-notifications-local-only.md)

## Changed by Change 21

[D-223](D-223-change-21-the-companys-task-codes.md): a project an employee adds allows the **standard** task list. The shared pieces (similar names, the daily limit, the checks of what is typed) moved to `apps/projects/services/adding.py`, which tasks use too ([D-224](D-224-change-21-add-a-missing-task.md)); the search box script is now `projects/search_box.js`.
