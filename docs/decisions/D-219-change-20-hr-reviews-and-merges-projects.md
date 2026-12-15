# D-219: Change 20 – HR reviews added projects and merges duplicates

- **Status:** Accepted
- **Area:** Data
- **From:** Change 20 – the company's project codes; employees add a missing project (commit `af58f6a`)
- **Recorded:** 2026-12-14

## Context

Projects employees add ([D-218](D-218-change-20-add-a-missing-project.md)) need HR's eye: the code may
be pending or wrong, the name may differ from the company's, and one may be a duplicate.

## Decision

- **Admin → Projects → Projects to review** (`review.projects_to_review`): every **active** project
  someone added from a week grid that HR hasn't marked reviewed, and every active project with **Code
  pending** — reviewed or not, until it has a code. Closed and merged projects are not listed. It
  shows the code, name, description, who added it, when, the **hours logged** (counted hours only,
  [D-213](D-213-change-18-hours-after-the-last-working-day.md)) and the number of people.
- **Set or correct the code, rename, close** (clear Active): on the project's own Admin page
  ([D-217](D-217-change-20-the-companys-project-codes.md)). **Mark reviewed**: audited once
  (`reviewed_by`, `reviewed_at`).
- **Merge into…** (`apps/projects/services/merge.py`): HR chooses the project it really is (a list of
  the active projects), sees what moves — entries, hours, people, weeks, and the tasks the target will
  also allow — and confirms. In one transaction, with everyone affected locked
  (`approvals.lock_person`):
  - every time entry of the merged project moves to the target; **only its project changes** —
    minutes, times, day, task, reason, the week's status, submission and approval stay as they are;
  - the target **also allows the tasks those entries use** (the owner's choice; audited as a tasks
    change "merged_from");
  - the merged project is **kept** (never deleted, [D-87](D-087-d-26-ends-for-directory-data-only.md)):
    inactive, `merged_into` the target, and its **code freed**, so HR can give it to the target;
  - one audit row lists the entries, people, weeks, hours, tasks added and the freed code.
  - **Payroll never sees projects**, so no payroll week, adjustment or register changes and nothing is
    republished; costs and budget use follow the hours to the target.
  - **Refused:** merging into itself, into a closed or merged project, or a project merged already.
- **A week open in someone's browser** that saves the merged project saves to the target (and on, if
  that was merged later): `merge.current_projects`, read by the week form, so nobody's typing is lost.
- **Who:** `permissions.can_review_projects` — today HR admins.

## Consequences

- **Checked by:** [T-458](../testing.md#t-458), [T-459](../testing.md#t-459), [T-460](../testing.md#t-460), [T-464](../testing.md#t-464)
- **Cited in code:** [`apps/projects/services/review.py`](../../apps/projects/services/review.py), [`apps/projects/services/merge.py`](../../apps/projects/services/merge.py), [`apps/projects/admin.py`](../../apps/projects/admin.py), [`apps/timesheets/forms.py`](../../apps/timesheets/forms.py)
- **Related decisions:** [D-217](D-217-change-20-the-companys-project-codes.md), [D-218](D-218-change-20-add-a-missing-project.md), [D-213](D-213-change-18-hours-after-the-last-working-day.md), [D-15](D-015-append-only-means-snapshot-and-hours-fields.md)
