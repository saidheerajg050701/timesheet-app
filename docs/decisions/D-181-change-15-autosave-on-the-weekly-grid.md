# D-181: Change 15 – autosave on the weekly grid

- **Status:** Accepted
- **Area:** Timesheets
- **From:** Change 15 (UI-2) – Smooth interactions, Part A (not committed yet)
- **Recorded:** 2026-12-08

## Context

A week was only saved when the employee pressed Save draft; closing the tab lost what was
typed. The owner asked for the grid to save itself, with the same checks as Save draft, never
submitting, never touching a week that cannot be changed, and never on a manager's edit. The
owner left the audit question to be decided here. It affects FR-8 in the
[requirements](../requirements.md).

## Decision

**What it is.** `weeks.autosave_week(employee, week_start, entries, now=)` is Save draft
without the button: it calls `save_week(..., submit=False)`, so every entry rule, `WeekLocked`
and the "submitted meanwhile" check are the same code. It cannot submit: the address
`POST /timesheets/<week>/autosave/` (`timesheet_autosave`) does not read the posted
`action`. It writes nothing when the entries equal what is saved, and nothing when the week
has no timesheet yet and nothing was entered (the week stays "Not started").

**Where.** Only the employee's own week page, and only while the week can be changed (Not
started, Draft, Reopened — `calendar.week_state`): only then does the form carry
`data-autosave-url`. A submitted, locked or approved week is refused by the service (403), and
the address has no employee in it — it is always the logged-in person's own week. Edit
directly and the Approvals edit have no autosave address at all: a manager's edit stays an
explicit save ([D-140](D-140-edit-from-approvals.md)).

**When.** About 1.5 seconds after a change is finished: when a day's box is closed, a slot is
removed, or a row action is done — not on each keystroke, because a half-typed time would only
produce an error. One save at a time; a change made during a save is saved afterwards.
If Save draft or Submit is pressed while an autosave is still on its way, the button's save
waits for it, so the button always has the last word.
Leaving the page by a link inside the app saves first
([D-179](D-179-change-15-pages-without-a-reload.md)).

**What the employee sees.** A note beside the buttons: "Saving…", then "Saved at 10:42 AM"
(company time), or "Could not save: <the first problem>" — the full list appears on its cells
as before when Save draft is pressed. The Status badge and tile turn Draft after the first
save. If the server cannot be reached the note says so and the changes stay on the page; if
the login has expired the note says that, and the person is taken to the login page and back
to the same week ([D-179](D-179-change-15-pages-without-a-reload.md)). After a failed
autosave, leaving by a link or by Back tries once more and then asks before anything is lost.
Save draft and Submit remain, and are all there is when JavaScript is off or fails.

**Emails.** None. A draft save calls no notification hook, and autosave uses that path; only
the events of [D-175](D-175-change-13-email-notifications-local-only.md) send email.

**Audit log.**
- A **Draft / Not started** week: no audit row — exactly as Save draft
  ([D-51](D-051-a-reopened-past-week-stays-editable-by.md) audits reopened weeks only). The
  SUBMIT row records what was submitted.
- A **Reopened** week: Save draft already writes one UPDATE row with the entries before and
  after whenever they change. An autosave does the same, and its row is marked
  `"autosave": true` in `after`. That is one row per finished change (a closed day box),
  never one per keystroke, and none when nothing changed. Rows are not merged afterwards: an
  audit row is never edited.

## Consequences

- **Checked by:** [T-312](../testing.md#t-312), [T-313](../testing.md#t-313), [T-314](../testing.md#t-314), [T-320](../testing.md#t-320), [T-321](../testing.md#t-321), [T-324](../testing.md#t-324), [T-326](../testing.md#t-326); [T-167](../testing.md#t-167) updated
- **Cited in code:** [`apps/timesheets/services/weeks.py`](../../apps/timesheets/services/weeks.py), [`apps/timesheets/views/weeks.py`](../../apps/timesheets/views/weeks.py), [`apps/timesheets/urls.py`](../../apps/timesheets/urls.py), [`apps/timesheets/static/timesheets/grid.js`](../../apps/timesheets/static/timesheets/grid.js), [`apps/timesheets/templates/timesheets/week.html`](../../apps/timesheets/templates/timesheets/week.html)
