# D-227: Change 21 – the projects file's allowed tasks and Code pending tasks

- **Status:** Accepted
- **Area:** Data
- **From:** Change 21 – employees add a missing task (commit `199aaee`)
- **Recorded:** 2026-12-15

## Context

The projects file's optional `allowed_tasks` column lists task codes
([D-203](D-203-change-16-real-data-import.md), [D-221](D-221-change-20-project-import-takes-the-companys-codes.md)).
With tasks that have no code yet ([D-223](D-223-change-21-the-companys-task-codes.md)) and a standard
task list, the column must keep working.

## Decision

- `allowed_tasks` holds the company's task codes; **capitals and spaces don't matter**, as in
  Admin. An unknown code is refused, as before ("task ZZ does not exist.").
- A task still **Code pending** can't be named in a file, so it **stays allowed** on a project whose
  list a file sets (`project_import.import_projects`).
- A **new project** without the column (or with it empty) starts with the **standard tasks**, not
  "every active task".
- The preview names a Code pending task by its name: "Data migration (Code pending)".
- The template `data/import-templates/projects.csv` keeps its codes; the runbook's table says the
  same (T-415).

## Consequences

- **Checked by:** [T-477](../testing.md#t-477), [T-476](../testing.md#t-476), [T-412](../testing.md#t-412), [T-415](../testing.md#t-415)
- **Cited in code:** [`apps/projects/services/project_import.py`](../../apps/projects/services/project_import.py)
- **Related decisions:** changes [D-203](D-203-change-16-real-data-import.md) and [D-221](D-221-change-20-project-import-takes-the-companys-codes.md); [D-223](D-223-change-21-the-companys-task-codes.md)

## Changed by Change 22

[D-231](D-231-change-22-download-current-data.md): Download current data writes a project's allowed task codes; Code pending tasks can't be named and stay allowed, so a download uploaded back changes nothing.
