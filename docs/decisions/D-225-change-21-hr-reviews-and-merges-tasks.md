# D-225: Change 21 – HR reviews added tasks, makes them available everywhere, merges duplicates

- **Status:** Accepted
- **Area:** Data
- **From:** Change 21 – employees add a missing task (commit `199aaee`)
- **Recorded:** 2026-12-15

## Context

Tasks added by employees ([D-224](D-224-change-21-add-a-missing-task.md)) need HR's eye: the code,
the name, whether every project should have it, and duplicates. The same review as for projects
([D-219](D-219-change-20-hr-reviews-and-merges-projects.md)), reusing its pieces.

## Decision

- **Admin → Projects → Tasks → "Tasks to review (n)"** (`review.tasks_to_review`; HR admins,
  `permissions.can_review_projects`, which now covers tasks too): every active task added from a
  week grid and not yet reviewed, and every active task with Code pending — with the code or Code
  pending, name, description, who added it, when, on which project, where it is allowed, and the
  **hours logged** (counted hours, [D-213](D-213-change-18-hours-after-the-last-working-day.md))
  with the number of people.
- **Set code / rename / close:** on the task's own Admin page (the code is editable, checked and
  audited, [D-223](D-223-change-21-the-companys-task-codes.md)).
- **Mark reviewed** (`review.mark_reviewed`, shared with projects; audited once). A Code pending
  task stays listed until it has a code.
- **Make available on all projects** (`review.make_available_everywhere`; the owner's choice): a
  preview lists the active projects that will also allow it, then it is added to every one of them
  **and joins the standard task list**, so projects added later start with it too. One audit row on
  the task lists the projects. A closed or merged task is refused.
- **Merge into…** (`merge.merge_task`, next to the project merge; one transaction, everyone
  affected locked with `approvals.lock_person`):
  - every time entry of the duplicate moves to the target task — **only the task changes**;
  - every project that allowed the duplicate, or has entries with it, also allows the target;
  - the duplicate becomes inactive, points to the target, **leaves every project's list** and its
    code is **freed** (HR may give it to another task); it is never deleted;
  - **not changed:** minutes, times, dates, projects of entries, week status, submitted, approvals,
    pay, payroll weeks, adjustments and registers — payroll never sees tasks, nothing is
    republished;
  - **refused:** into itself, into a closed or merged task, or a task already merged;
  - a week still open in a browser that saves the merged task saves the target
    (`tasks.task_reader`, the week form's one rule);
  - audited: one row on the duplicate (entries, minutes, people, weeks, the projects that now allow
    the target, the freed code) and one on the target (the projects that now allow it).
- The preview shows the entries, hours, people, weeks and the projects that will also allow the
  target before HR confirms.

## Consequences

- **Checked by:** [T-473](../testing.md#t-473), [T-474](../testing.md#t-474), [T-480](../testing.md#t-480), [T-235](../testing.md#t-235)
- **Cited in code:** [`apps/projects/services/review.py`](../../apps/projects/services/review.py), [`apps/projects/services/merge.py`](../../apps/projects/services/merge.py), [`apps/projects/services/tasks.py`](../../apps/projects/services/tasks.py), [`apps/projects/admin.py`](../../apps/projects/admin.py), [`apps/projects/templates/admin/projects/task/review.html`](../../apps/projects/templates/admin/projects/task/review.html)
- **Related decisions:** follows [D-219](D-219-change-20-hr-reviews-and-merges-projects.md); [D-223](D-223-change-21-the-companys-task-codes.md), [D-224](D-224-change-21-add-a-missing-task.md), [D-213](D-213-change-18-hours-after-the-last-working-day.md)
