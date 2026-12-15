# D-229: Change 22 – column matching for every kind; skipped when every column is known

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

Change 18 let HR upload the company's own people file and match its columns
([D-210](D-210-change-18-the-company-file-as-it-is.md)). The other files needed the app's own
column names, and dates like 01/02/2026 were refused there.

## Decision

- **Every kind** has a matching spec (`column_matching.SPECS`): its fields with the labels HR sees,
  the required ones, the usual headings for a first guess, and its date columns (people:
  hire_date, end_date; projects: costs_from; pay: effective_from). The people spec keeps the full
  name and its split.
- The matching is **saved per kind** (`ImportMatching`, audited), offered for the next file and
  editable.
- **Skipped when every column is known** (`column_matching.recognised`, the owner's choice): its
  field's own name, or the saved matching (a column saved as Ignore too). Then the upload goes
  straight to the check; a usual-name guess is confirmed by HR on the page first. **Change column
  matching** on the check opens the page with the choices used. This applies to the people file
  too, which always showed the page before.
- **Dates** of the projects and pay files are read like the people file's
  (`file_values`): 2026-01-31, 31/01/2026, Jan 31, 2026 or date cells; a column of dates that can
  mean two days asks day or month first. Those files accepted only 2026-01-31 before.
- Every rule about the values stays in each kind's own import service.

## Consequences

- **Checked by:** [T-482](../testing.md#t-482), [T-432](../testing.md#t-432), [T-433](../testing.md#t-433), [T-410](../testing.md#t-410), [T-260](../testing.md#t-260), [T-443](../testing.md#t-443), [T-489](../testing.md#t-489)
- **Cited in code:** [`apps/directory/services/column_matching.py`](../../apps/directory/services/column_matching.py), [`apps/directory/import_pages.py`](../../apps/directory/import_pages.py)
- **Related decisions:** changes [D-210](D-210-change-18-the-company-file-as-it-is.md) and [D-203](D-203-change-16-real-data-import.md)
