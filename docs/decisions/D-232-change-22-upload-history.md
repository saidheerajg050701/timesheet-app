# D-232: Change 22 – the upload history, and how long files are kept

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

HR needs to see what was uploaded, by whom and with what result — also when an upload was refused —
and to get a file back for a while, without keeping private files for ever.

## Decision

- **Every upload gets a row** as soon as the file arrives (`directory.DataUpload`,
  `services/upload_history.py`): **refused**, **checked, not imported**, or **imported** — who,
  when, the file name, the kind, rows **added, updated, unchanged, ended** (employment ended;
  projects or tasks closed) and **refused** (lines with a problem), the result in words, the
  warnings shown and whether "I have checked this" was ticked. Never an amount.
- **The file is kept** `UPLOAD_FILES_KEEP_DAYS` days (setting, default 30): in the row, or — a pay
  file — in the payroll database (`compensation.PayUploadFile`, by number, D-207). Downloading a
  kept file is audited (EXPORT); a pay file needs pay access and is recorded in Pay views.
- **Removal needs no scheduler:** whenever Data uploads or the history opens and after every upload
  (`remove_expired`); `manage.py remove_old_upload_files` does the same for a scheduler the company
  may add. Each removal is one audit row (DELETE, system actor `upload-retention`, the upload
  numbers); the history then says "File removed on …".
- **Admin → Data uploads → Upload history** (newest first, 100 a page): HR admins only (the Admin's
  door); a kept file's link only for a kind the person may upload.

## Consequences

- **Checked by:** [T-486](../testing.md#t-486), [T-481](../testing.md#t-481), [T-489](../testing.md#t-489), [T-59](../testing.md#t-59)
- **Cited in code:** [`apps/directory/services/upload_history.py`](../../apps/directory/services/upload_history.py), [`apps/directory/models.py`](../../apps/directory/models.py), [`apps/compensation/models.py`](../../apps/compensation/models.py), [`apps/directory/management/commands/remove_old_upload_files.py`](../../apps/directory/management/commands/remove_old_upload_files.py), [`apps/directory/upload_pages.py`](../../apps/directory/upload_pages.py)
- **Related decisions:** [D-207](D-207-change-17-pay-in-the-payroll-database.md), [D-202](D-202-change-16-who-viewed-pay.md), [D-228](D-228-change-22-data-uploads-page.md)
