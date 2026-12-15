# D-234: Change 22 – the guide for HR, inside the app

- **Status:** Accepted
- **Area:** Documentation
- **From:** Change 22 – keep the system up to date by uploading files (commit pending)
- **Recorded:** 2026-12-15

## Context

HR keeps the data current without a developer, and won't open files in the code: the guide must be
where they work.

## Decision

- **The guide:** `docs/runbooks/maintaining-data.md`, in plain words with screenshots of the demo
  company: how every upload works, the monthly routine, a new joiner, a leaver, a new project or
  task, a new manager, a pay change, a refused upload, a warning, the history.
- **Inside the Admin** (the owner's choice): Data uploads → **How to keep the data up to date**
  shows that same file (one copy) through `services/guide.py`, a small reader for the simple
  writing the guide uses — headings, paragraphs, lists, bold, code, web links and pictures on their
  own line. Everything is escaped; a link goes only to an http(s) address; no package is added.
- **Pictures** live in `apps/directory/static/directory/guide/` and are named from the guide as
  `../../apps/directory/static/…`, so GitHub shows them too. They are made by
  `GUIDE_PICTURES=1 uv run pytest scripts/visual_review/test_guide_pictures.py`.
- A test keeps the guide within what the reader knows (`guide.problems`) and checks that every
  picture exists.

## Consequences

- **Checked by:** [T-488](../testing.md#t-488)
- **Cited in code:** [`apps/directory/services/guide.py`](../../apps/directory/services/guide.py), [`apps/directory/upload_pages.py`](../../apps/directory/upload_pages.py), [`scripts/visual_review/test_guide_pictures.py`](../../scripts/visual_review/test_guide_pictures.py)
- **Related decisions:** [D-228](D-228-change-22-data-uploads-page.md)
