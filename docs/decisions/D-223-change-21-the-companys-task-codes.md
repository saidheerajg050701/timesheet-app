# D-223: Change 21 – tasks carry the company's own codes; the standard task list

- **Status:** Accepted
- **Area:** Data
- **From:** Change 21 – employees add a missing task (commit `199aaee`)
- **Recorded:** 2026-12-15

## Context

Since Change 10 a task's code was typed once by HR and then fixed ([D-148](D-148-tasks.md)), and a
new project started with **every active task** ([D-149](D-149-allowed-tasks-per-project.md)). The
team leader decided that employees can add a missing task the way they add a missing project
(Change 20, [D-217](D-217-change-20-the-companys-project-codes.md)–[D-221](D-221-change-20-project-import-takes-the-companys-codes.md)),
with its code if they know it or as "Other" (Code pending). So task codes need the same rules as
project codes, and a task one employee adds on one project must not land on every new project by
itself. This decision **changes D-148 and D-149**.

## Decision

- **One code service, two kinds.** `apps/projects/services/codes.py` holds the rules once
  (`Codes`) for projects (`codes.PROJECTS`) and tasks (`codes.TASKS`): normalize (capitals, no
  spaces: `" dev "` is `DEV`), the format, uniqueness, the label ("Code pending") and the audit id
  (the code, or "pending #<id>"). The project functions keep their Change 20 names.
- **The format is a setting:** `TASK_CODE_PATTERN` (at the start `[A-Z0-9]{2,10}`: 2 to 10 letters
  or digits) and `TASK_CODE_FORMAT` (the same in words, used in messages); a pattern that is not
  valid stops the app at start-up (check `projects.E002`). **Codes saved before** — PLN, DES, DEV,
  TST, REL, SUP, SEC, DOC, MTG — keep working whatever the format.
- **No code yet = "Code pending"** (empty in the database, [D-226](D-226-change-21-tasks-known-by-their-id.md)),
  never a made-up code. A check constraint (`task_code_normalized`) refuses any other spelling and an
  empty code, as for projects.
- **HR may set, correct or clear a task's code** in Admin → Projects → Tasks (it was read-only once
  added); every change is audited, by the code the task had. Entries point to the task itself, so
  nothing is lost when a code changes.
- **The standard task list** (`Task.standard`, `tasks.standard_tasks`): a new project starts with
  the standard tasks — Admin → Add project ticks them, a new project in a file without
  `allowed_tasks` gets them, a project an employee adds gets them (changes D-149 and
  [D-218](D-218-change-20-add-a-missing-project.md)). The nine tasks are standard; Admin → Add task
  ticks "Standard"; a task an employee adds is not, until HR makes it available on all projects
  ([D-225](D-225-change-21-hr-reviews-and-merges-tasks.md); the owner's choice: from then on new
  projects start with it too).
- **Order:** by sort order, then code, then name — a Code pending task after the coded ones of its
  sort order (`Task.BY_ORDER`, `Task.sort_key`). A task an employee adds gets the next sort order,
  so it is last.
- **Migration** `projects/0003_task_codes_and_review` first writes every existing code in capitals
  without spaces (it stops, changing nothing, if two would become one), then lets the code be empty
  and adds `standard` (yes for every existing task) and the fields of D-224/D-225. Undoing it works
  while every task has a code.

## Consequences

- **Checked by:** [T-467](../testing.md#t-467), [T-227](../testing.md#t-227), [T-473](../testing.md#t-473), [T-476](../testing.md#t-476)
- **Cited in code:** [`apps/projects/services/codes.py`](../../apps/projects/services/codes.py), [`apps/projects/models.py`](../../apps/projects/models.py), [`apps/projects/checks.py`](../../apps/projects/checks.py), [`apps/projects/admin.py`](../../apps/projects/admin.py), [`apps/projects/services/project_admin.py`](../../apps/projects/services/project_admin.py), [`apps/projects/services/tasks.py`](../../apps/projects/services/tasks.py), [`apps/projects/migrations/0003_task_codes_and_review.py`](../../apps/projects/migrations/0003_task_codes_and_review.py)
- **Related decisions:** changes [D-148](D-148-tasks.md) and [D-149](D-149-allowed-tasks-per-project.md); follows [D-217](D-217-change-20-the-companys-project-codes.md); [D-224](D-224-change-21-add-a-missing-task.md), [D-225](D-225-change-21-hr-reviews-and-merges-tasks.md), [D-226](D-226-change-21-tasks-known-by-their-id.md)
