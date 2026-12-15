# D-228: Change 22 – one page for every upload: Admin → Data uploads

- **Status:** Accepted
- **Area:** Data
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

The team leader wants maintenance to need no developer: HR keeps the data current by uploading
Excel or CSV files, and employees create their own login and enter time. The import pages of
Change 16 ([D-203](D-203-change-16-real-data-import.md)) were made for the first load and sat under
Admin → Employees → Import data.

## Decision

- **Admin → Data uploads** (`/admin/data-uploads/`, `apps/directory/upload_pages.py` on the Admin
  site) has a card per kind, in the order they build on each other: **Teams, People, Projects,
  Tasks, Pay** (`import_pages.KINDS`). Each card shows its last upload (when, by whom, the result
  in words), its saved column matching, **Upload**, **Download current data** and the empty
  templates. Below: the latest uploads, **Upload history** and **How to keep the data up to date**.
- Linked from the Admin header (next to Pending approvals) and from the Employees list, where
  "Import data" was.
- **One flow** for every kind (`import_pages.import_page`): the file is kept in the history →
  its columns are matched ([D-229](D-229-change-22-column-matching-for-every-kind.md)) → the
  check shows what it would do and its warnings ([D-233](D-233-change-22-warnings-before-confirming.md))
  → confirm. After an import the page goes back to Data uploads.
- **Who:** the Admin's door (HR admins); a card and its pages only for a kind
  `permissions.can_import` allows (pay: pay access) — unchanged.
- **Old addresses still work:** Import data opens Data uploads; the employees, teams, projects
  and pay import pages open the kind's new page; a form still open on an old address and posted
  there is handled. The employees "Export CSV" and the "Pay CSV" stay.

## Consequences

- **Checked by:** [T-481](../testing.md#t-481), [T-414](../testing.md#t-414), [T-419](../testing.md#t-419), [T-373](../testing.md#t-373), [T-490](../testing.md#t-490)
- **Cited in code:** [`apps/directory/upload_pages.py`](../../apps/directory/upload_pages.py), [`apps/directory/import_pages.py`](../../apps/directory/import_pages.py), [`apps/directory/admin_site.py`](../../apps/directory/admin_site.py), [`apps/directory/admin.py`](../../apps/directory/admin.py), [`apps/compensation/admin.py`](../../apps/compensation/admin.py)
- **Related decisions:** changes [D-203](D-203-change-16-real-data-import.md); [D-229](D-229-change-22-column-matching-for-every-kind.md) – [D-234](D-234-change-22-the-guide-for-hr.md)
