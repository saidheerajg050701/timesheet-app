# D-231: Change 22 – Download current data: the round trip

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

To change the data by file, HR needs it in the upload's own format: change it, upload it back.

## Decision

- **Download current data** on each card gives an Excel file in **exactly the columns its upload
  reads** (`downloads.py` lays it out; what it holds is each import's own `current_rows()`): dates
  as date cells, amounts and hours as numbers, true/false as words, everything else text (0042
  keeps its zeros), formula-safe (D-92; the reader removes the guard).
- **What it holds:** people — everyone, also those who left, never a role (D-211); teams; projects
  and tasks — all but merged ones, Code pending with an empty code, a project's allowed task
  codes (Code pending tasks stay allowed, D-227); pay — **one line per person and date, the pay
  that stands after a correction**: the full history can hold a correction next to the record it
  corrects, and the pay file refuses two lines for one person and date.
- **Uploaded back unchanged it changes nothing**: no change, no warning ("The app already has
  exactly this"); only the history row is written.
- **Who:** as for uploading (`permissions.can_import`); every download writes an EXPORT audit row;
  a pay download needs pay access and is recorded in Pay views before the file is sent
  ([D-202](D-202-change-16-who-viewed-pay.md)).

## Consequences

- **Checked by:** [T-484](../testing.md#t-484), [T-485](../testing.md#t-485), [T-490](../testing.md#t-490)
- **Cited in code:** [`apps/directory/services/downloads.py`](../../apps/directory/services/downloads.py), [`apps/directory/services/importer.py`](../../apps/directory/services/importer.py), [`apps/directory/services/team_import.py`](../../apps/directory/services/team_import.py), [`apps/projects/services/project_import.py`](../../apps/projects/services/project_import.py), [`apps/projects/services/task_import.py`](../../apps/projects/services/task_import.py), [`apps/compensation/services/pay_import.py`](../../apps/compensation/services/pay_import.py), [`apps/directory/upload_pages.py`](../../apps/directory/upload_pages.py)
- **Related decisions:** [D-202](D-202-change-16-who-viewed-pay.md), [D-211](D-211-change-18-roles-never-from-a-file.md), [D-166](D-166-employee-pay-is-history.md)
