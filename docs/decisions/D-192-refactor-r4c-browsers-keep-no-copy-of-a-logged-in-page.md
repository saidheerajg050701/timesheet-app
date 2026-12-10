# D-192: Refactor R4c – browsers keep no copy of a logged-in page

- **Status:** Accepted
- **Area:** Security
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

Only the Django Admin told browsers not to keep a copy of its pages. Every other page was sent
without that instruction, so a browser could show its saved copy again on Back without asking
the server — also after the login had ended on the server (it ran out, HR deactivated the
person, the password was changed). The review reproduced it with Reports → Project budget,
hourly rates included. After a normal Log out the browser did ask the server.

## Decision

`apps/directory/middleware.py: NoStoreMiddleware` adds **`Cache-Control: no-store`** to every
answer given to a logged-in person: pages, "not allowed" pages, CSV and Excel downloads, the
pieces of a page fetched in the background, the Admin (which already had it). Static files
(CSS, JavaScript, the font, icons) hold nothing private and keep their own caching
([D-131](D-131-static-files-are-revalidated-on-every-page.md)); the login and sign-up pages keep what Django sends.

What a person notices: nothing, except that Back to a page opened as a whole page asks the
server again (and shows the login page when the login has ended). It is the second cause of
T-323's failure taken away at the root ([D-191](D-191-refactor-r4c-browser-tests-wait-until-a-page-is-ready.md)).

## Consequences

- **Checked by:** [T-363](../testing.md#t-363), [T-358](../testing.md#t-358)
- **Cited in code:** [`apps/directory/middleware.py`](../../apps/directory/middleware.py), [`config/settings/base.py`](../../config/settings/base.py)
- **Related decisions:** [D-179](D-179-change-15-pages-without-a-reload.md), [D-167](D-167-only-admins-see-or-change-pay.md), [D-170](D-170-reports-project-budget-who-sees-what.md)
