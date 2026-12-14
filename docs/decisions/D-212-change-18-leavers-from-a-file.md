# D-212: Change 18 – leavers from a file, and people missing from it

- **Status:** Accepted
- **Area:** Data
- **From:** Change 18 – import the company's employee file as it is (commit pending)
- **Recorded:** 2026-12-14

## Context

A company's file says who left with an end date or a status column. The import treated status and
end date separately and checked leavers more loosely than Admin → Deactivate.

## Decision

- **End date passed (or today):** employment ends now — inactive, logged out — with **the same
  checks as Admin → Deactivate**, from one shared function (`rules.ending_problems`: not
  yourself, reports to reassign first, not before the start date; the last active admin checked
  once).
- **End date in the future:** saved; the person stays active (and can log in) until then; the
  preview lists them as "leaving later". Nothing ends employment by itself on that day: a later
  file or HR does.
- **Status column:** active / employed / current → active; inactive / terminated / left / leaver
  / resigned / retired / former → inactive (no end date: today); other words are a line error
  naming the accepted ones; a status that contradicts the end date is a line error. An empty
  status says nothing.
- **People in the app but not in the file** (active ones) are listed in the preview for HR to
  decide; they are never deactivated or deleted by an import.
- A start date later than the person's first hours is refused, as on the employee's page.

## Consequences

- The IMPORT audit row counts who ends, who leaves later and who is missing (never their names).
- **Changes:** [D-203](D-203-change-16-real-data-import.md) (status and end date of the employees file), [D-90](D-090-deactivate.md) (its checks now shared).
- **Checked by:** [T-54](../testing.md#t-54), [T-437](../testing.md#t-437), [T-142](../testing.md#t-142)
- **Cited in code:** [`apps/directory/services/importer.py`](../../apps/directory/services/importer.py), [`apps/directory/services/rules.py`](../../apps/directory/services/rules.py), [`apps/directory/services/directory_admin.py`](../../apps/directory/services/directory_admin.py)
- **Related decisions:** [D-19](D-019-add-employee-end-date-nullable-set-on.md), [D-90](D-090-deactivate.md), [D-213](D-213-change-18-hours-after-the-last-working-day.md)
