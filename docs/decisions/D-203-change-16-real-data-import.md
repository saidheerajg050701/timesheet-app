# D-203: Change 16 – loading real data from files

- **Status:** Accepted
- **Area:** Data
- **From:** Change 16 – ready for real data, Part C (`5274f9e`)
- **Recorded:** 2026-12-10

## Context

The company will load its own employees, teams, projects and pay. There were two imports, for
employees and pay, each with its own copy of the upload page, CSV only, and every column had to
be there. The company's export format isn't known yet.

## Decision

**Admin → Employees → Import data**: four files in the order they build on each other — teams,
employees, projects, pay — each upload → check → confirm, all or nothing per file, HR admins only.
`docs/runbooks/real-data-import.md` is the guide; its column tables are the same as the import's
(T-415), and templates with made-up rows are in `data/import-templates/` (the Excel ones are made
from the CSV).

- **One reader** (`apps/directory/services/uploads.py`) for CSV and .xlsx. Columns are found by their names, in any
  order and spelling of capitals, spaces and hyphens. Unknown columns are left out and named in
  the preview; their values go nowhere, not even into the preview's hidden field. Limits: 1 MB,
  20,000 lines, 50 MB unpacked.
- **One page** (`apps/directory/import_pages.py`) and one run (`apps/directory/services/data_import.py`): the
  preview does everything and rolls it back; confirming checks again. One audit row IMPORT per
  file (name, lines, counts) next to the row per change. Email is suppressed and no login account
  is made ([D-198](D-198-change-16-sign-up-by-invitation.md)).
- **The rules stay where they were:** `importer.py`, `pay_import.py`. The team rule moved to
  `team_import.py` and is used by the teams and the employees file. Projects go through
  `project_admin.py` like the Admin's pages.
- **Only what can't be left out is required:** the employee's ID, email, names and job title; a
  team's name and department; a project's name; pay's employee, type and date. A missing optional
  column changes nothing for what exists.
- **Projects** are found by the app's code or by their name, so a file can be imported again. The
  app still gives every code ([D-155](D-155-project-i-codes.md)); a company's own number goes into the name.
- **Dates** only as 2026-01-31 (or real Excel dates): 01/02/2026 can mean two days.
- CSV and Excel files outside `data/` are ignored by Git and refused by the commit check.

## Consequences

- Changes [D-92](D-092-employee-csv-in-admin.md): fewer required columns, Excel, one page; the old addresses still work. The
  employee export is unchanged.
- **Checked by:** [T-142](../testing.md#t-142), [T-143](../testing.md#t-143), [T-260](../testing.md#t-260), [T-338](../testing.md#t-338), [T-372](../testing.md#t-372), [T-373](../testing.md#t-373), [T-407](../testing.md#t-407), [T-408](../testing.md#t-408), [T-409](../testing.md#t-409), [T-410](../testing.md#t-410), [T-411](../testing.md#t-411), [T-412](../testing.md#t-412), [T-413](../testing.md#t-413), [T-414](../testing.md#t-414), [T-415](../testing.md#t-415), [T-419](../testing.md#t-419)
- **Cited in code:** [`apps/directory/services/uploads.py`](../../apps/directory/services/uploads.py), [`apps/directory/services/team_import.py`](../../apps/directory/services/team_import.py), [`apps/directory/services/importer.py`](../../apps/directory/services/importer.py), [`apps/directory/services/data_import.py`](../../apps/directory/services/data_import.py), [`apps/directory/import_pages.py`](../../apps/directory/import_pages.py), [`apps/directory/admin.py`](../../apps/directory/admin.py), [`apps/projects/services/project_import.py`](../../apps/projects/services/project_import.py), [`apps/compensation/services/pay_import.py`](../../apps/compensation/services/pay_import.py)
- **Related decisions:** [D-92](D-092-employee-csv-in-admin.md), [D-155](D-155-project-i-codes.md), [D-167](D-167-only-admins-see-or-change-pay.md), [D-202](D-202-change-16-who-viewed-pay.md)

## Changed by Change 18

[D-210](D-210-change-18-the-company-file-as-it-is.md): the employees file is matched column by column; [D-211](D-211-change-18-roles-never-from-a-file.md): no role from a file; [D-212](D-212-change-18-leavers-from-a-file.md): leavers and missing people.

## Changed by Change 20

[D-221](D-221-change-20-project-import-takes-the-companys-codes.md): the projects file's `code` column is the company's code, taken as given; a new code adds the project with it, a line without a code adds one with Code pending.

## Changed by Change 21

[D-227](D-227-change-21-projects-file-and-task-codes.md): `allowed_tasks` codes are normalized like the Admin's; a Code pending task stays allowed when a file sets a project's list; a new project without the column gets the standard tasks.

## Changed by Change 22

[D-228](D-228-change-22-data-uploads-page.md): the import pages moved to **Admin → Data uploads** (old addresses still work), with a tasks file ([D-230](D-230-change-22-the-tasks-file.md)), column matching for every file ([D-229](D-229-change-22-column-matching-for-every-kind.md)), Download current data ([D-231](D-231-change-22-download-current-data.md)), the upload history ([D-232](D-232-change-22-upload-history.md)) and warnings before confirming ([D-233](D-233-change-22-warnings-before-confirming.md)).
