# D-221: Change 20 – the projects file takes the company's codes as given

- **Status:** Accepted
- **Area:** Data
- **From:** Change 20 – the company's project codes; employees add a missing project (commit `af58f6a`)
- **Recorded:** 2026-12-14

## Context

The projects file of the import page ([D-203](D-203-change-16-real-data-import.md)) could only name a
code the app had made; a new project always got the next I-code. With the company's own codes
([D-217](D-217-change-20-the-companys-project-codes.md)) the file must carry them.

## Decision

- The `code` column is **the company's code, taken as given** (`codes.normalize`: capitals and spaces
  don't matter; a new code must fit `PROJECT_CODE_FORMAT`).
- A code that exists **updates** that project (also its name). A **new** code adds the project with it —
  or gives it to the **one Code pending project of that name** (how HR fills in codes in bulk); a name
  that belongs to a project with another code is refused, as is a name shared by several Code pending
  projects.
- A line **without** a code finds the project by its name as before; a new name adds a project with
  **Code pending** (was: the next I-code). The preview names it so.
- A code twice in one file (however written) is refused. Merged projects are never matched.
- The template `data/import-templates/projects.csv` has made-up company codes, and the runbook's table
  says the same (T-415).

## Consequences

- **Checked by:** [T-412](../testing.md#t-412), [T-415](../testing.md#t-415), [T-409](../testing.md#t-409)
- **Cited in code:** [`apps/projects/services/project_import.py`](../../apps/projects/services/project_import.py), [`data/import-templates/projects.csv`](../../data/import-templates/projects.csv)
- **Related decisions:** changes [D-203](D-203-change-16-real-data-import.md); [D-217](D-217-change-20-the-companys-project-codes.md)

## Changed by Change 21

[D-227](D-227-change-21-projects-file-and-task-codes.md): the `allowed_tasks` column and Code pending tasks.

## Changed by Change 22

[D-230](D-230-change-22-the-tasks-file.md): the code-or-name rule of the projects file is shared with the tasks file (`file_lookup.Lookup`), its messages unchanged; dates in the file may be written as the company writes them ([D-229](D-229-change-22-column-matching-for-every-kind.md)).
