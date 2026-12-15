# D-210: Change 18 – the company's employee file, imported as it is

- **Status:** Accepted
- **Area:** Data
- **From:** Change 18 – import the company's employee file as it is (`83bbf5d`)
- **Recorded:** 2026-12-14

## Context

The company sends its employee data in its own Excel or CSV layout, with column names nobody knows
in advance ("Name", "User ID", "Working from" …). The import of [D-203](D-203-change-16-real-data-import.md) understood only its own
names, so HR would have had to edit the file.

## Decision

**HR matches the file's columns once; the rules stay in the importer.**

- **Upload → Match columns → preview → confirm** on Admin → Import data → Import employees. The
  match page lists each column with its first values and a choice: full name (or first + last
  name), user ID (employee code), email, start date ("working from"), and optional manager's user
  ID, team, department, job title, end date, status, work location, weekly hours — or *Ignore*.
  It is pre-filled from the saved matching, else from the usual names.
- Refused before the preview: a needed field without a column, one field on two columns, full
  name together with first or last name. Ignored columns are named in the preview.
- **Saved on confirm**, in the same step as the import (`ImportMatching`, one per kind), audited,
  and offered for the next file — still editable ("Change the matching" on the preview).
- **Values:** a full name is split — "Last, First" by the comma, otherwise the last word is the
  last name, with the particles before it (van, de, von, da, del, di, le, la, bin, al …) and a
  suffix after it (Jr., Sr., II, III); one word alone is a line error. Dates: Excel date cells
  and day numbers, 2026-04-03, 3/4/2026, 3.4.2026, 3 Apr 2026, April 3, 2026, 03-Apr-2026. The
  order of day and month is decided per column from the values that show it; if none does, the
  page **asks** (day first or month first, with an example from the file) and saves the answer
  with the matching. Dates written both ways in one column, or impossible dates, are line
  errors. Spaces are trimmed, emails lower-cased; the domain, duplicate IDs and emails and
  unknown managers stay the importer's line errors.
- **Start date is now required, job title optional** (empty for someone new).
- `services/column_matching.py` and `file_values.py` only turn the file into the importer's
  columns; every rule about the values is `importer.import_employees`, as before. The terminal
  `import_employees` still reads the template's own column names.
- A made-up example with other column names, `data/import-examples/company-employees.csv`, is
  offered on the page as CSV and as Excel (made from the same CSV, with real date cells).

## Consequences

- The match page shows the file's own first values, including columns that will be ignored:
  they are the uploader's own file.
- **Extends:** [D-203](D-203-change-16-real-data-import.md) (same preview, all or nothing, audit, no email, no account).
- **Checked by:** [T-430](../testing.md#t-430), [T-431](../testing.md#t-431), [T-432](../testing.md#t-432), [T-433](../testing.md#t-433), [T-434](../testing.md#t-434), [T-443](../testing.md#t-443)
- **Cited in code:** [`apps/directory/services/column_matching.py`](../../apps/directory/services/column_matching.py), [`apps/directory/services/file_values.py`](../../apps/directory/services/file_values.py), [`apps/directory/import_pages.py`](../../apps/directory/import_pages.py), [`apps/directory/services/uploads.py`](../../apps/directory/services/uploads.py)
- **Related decisions:** [D-203](D-203-change-16-real-data-import.md), [D-211](D-211-change-18-roles-never-from-a-file.md), [D-212](D-212-change-18-leavers-from-a-file.md)

## Changed by Change 22

[D-229](D-229-change-22-column-matching-for-every-kind.md): every kind of file is matched the same way, and the matching page is skipped when every column is known — also for the people file; **Change column matching** on the check opens it.
