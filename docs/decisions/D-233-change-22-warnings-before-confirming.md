# D-233: Change 22 – warnings before confirming, and "I have checked this"

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

A file can be right and still make a big change by mistake — a wrong column ending many people,
a manager left without their team, a finished project closed although people still book hours.

## Decision

- **Measured, not guessed:** the check runs the import, measures the data before and after
  (`upload_warnings.measure`) and undoes it all in both databases (`data_import.check`).
- **People file:** more than `UPLOAD_WARNING_PERCENT` % (setting, default 10) of the active people
  would end their employment; a manager who has people now would have nobody reporting to them.
- **Projects and tasks files:** one with logged hours (counted, D-213) would be closed; more than
  that share of them would get a different code.
- **Teams and pay:** no warnings (the owner's choice for pay). Never an amount in a warning.
- **The tick:** a file with warnings is imported only when HR ticks **I have checked this** — the
  page's box is required, and `data_import.confirm` refuses it otherwise (the check is shown again
  with the reason). A file without warnings needs no tick. The warnings and the tick are kept in
  the history ([D-232](D-232-change-22-upload-history.md)).

## Consequences

- **Checked by:** [T-487](../testing.md#t-487), [T-489](../testing.md#t-489), [T-424](../testing.md#t-424)
- **Cited in code:** [`apps/directory/services/upload_warnings.py`](../../apps/directory/services/upload_warnings.py), [`apps/directory/services/data_import.py`](../../apps/directory/services/data_import.py), [`apps/directory/import_pages.py`](../../apps/directory/import_pages.py)
- **Related decisions:** [D-213](D-213-change-18-hours-after-the-last-working-day.md), [D-212](D-212-change-18-leavers-from-a-file.md), [D-228](D-228-change-22-data-uploads-page.md)
