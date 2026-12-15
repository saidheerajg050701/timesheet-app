# D-217: Change 20 – projects carry the company's own codes

- **Status:** Accepted
- **Area:** Data
- **From:** Change 20 – the company's project codes; employees add a missing project (commit `af58f6a`)
- **Recorded:** 2026-12-14

## Context

Since Change 10b the app numbered projects itself: I-001, I-002, … ([D-155](D-155-project-i-codes.md)),
never typed or edited. The team leader decided that each project has a **fixed, unique code given by
the company**, and those codes are **not in order**. The app must stop numbering. This decision
**replaces D-155** and the demo part of [D-159](D-159-i-codes-everywhere-from-the-start.md).

## Decision

- **The code is the company's**, typed by HR (Admin → Projects, a projects file) or by the person who
  adds a project from a week grid ([D-218](D-218-change-20-add-a-missing-project.md)). One service
  reads every typed code: `apps/projects/services/codes.py`.
- **Compared without capitals and spaces:** a code is stored the way `codes.normalize` writes it (capitals,
  no spaces), so `" i-4711 "` is `I-4711`; the column is unique, and a check constraint
  (`project_code_normalized`) refuses any other spelling and an empty code.
- **The format is a setting:** `PROJECT_CODE_PATTERN` (a regular expression the whole code must match;
  at the start `I[A-Z0-9-]{1,19}`: "I", then letters, digits or dashes, at most 20 in all) and
  `PROJECT_CODE_FORMAT` (the same in plain words, used in messages). The owner changes both once the
  company says its format; a pattern that is not valid stops the app at start-up (check
  `projects.E001`). **Codes saved before** keep working, also when they don't fit a new format.
- **No code yet = "Code pending"** (empty in the database), never a made-up code
  ([D-220](D-220-change-20-code-pending-everywhere.md)).
- **HR may set, correct or clear a code** on the project's Admin page; every change is audited, by the
  code the project had (`codes.audit_id`: the code, or "pending #<id>").
- **No more numbers:** `Project.number`, `assign_code`, `format_code` and `next_number` are gone. Every
  list (search, Admin, reports, grid rows, charge-code tables) is sorted **by code as text, Code
  pending last by name** (`Project.BY_CODE` in the database, `Project.sort_key` in Python — the same
  order, as the databases sort in "C" order, D-188).
- **Migration** `projects/0002_company_codes` keeps every code as it is, drops the numbers and adds
  the fields of D-218/D-219; undoing it numbers every project again (its I-number when free, else the
  next) and gives a Code pending project the I-code of its number.
- **Demo:** the 8 projects get made-up company codes, not in order (I-4711 Customer Portal, I-0457
  Mobile App, I-9034 Data Warehouse, I-2203 Cloud Migration, I-6150 Service Desk Upgrade, I-1388 CRM
  Rollout, I-8027 Internal Operations, I-3592 Legacy Billing (closed)), plus one project an employee
  added (D-218).

## Consequences

- **Checked by:** [T-238](../testing.md#t-238), [T-239](../testing.md#t-239), [T-240](../testing.md#t-240), [T-241](../testing.md#t-241), [T-134](../testing.md#t-134), [T-452](../testing.md#t-452), [T-235](../testing.md#t-235)
- **Cited in code:** [`apps/projects/services/codes.py`](../../apps/projects/services/codes.py), [`apps/projects/models.py`](../../apps/projects/models.py), [`apps/projects/checks.py`](../../apps/projects/checks.py), [`apps/projects/admin.py`](../../apps/projects/admin.py), [`apps/projects/services/project_admin.py`](../../apps/projects/services/project_admin.py), [`apps/projects/services/projects.py`](../../apps/projects/services/projects.py), [`apps/projects/migrations/0002_company_codes.py`](../../apps/projects/migrations/0002_company_codes.py), [`apps/directory/services/demo/constants.py`](../../apps/directory/services/demo/constants.py)
- **Related decisions:** replaces [D-155](D-155-project-i-codes.md) and [D-159](D-159-i-codes-everywhere-from-the-start.md); changes [D-156](D-156-migration-timesheets-0008-project-i-codes.md), [D-157](D-157-project-search-box.md), [D-158](D-158-your-recent-projects.md); [D-188](D-188-refactor-r4b-postgresql-support.md)
