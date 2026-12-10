# D-195: Refactor R4c – a server error is logged to the console, without data

- **Status:** Accepted
- **Area:** Operations
- **From:** Refactor R4c – pre-handover fixes from the readiness review, Part A (commit pending)
- **Recorded:** 2026-12-10

## Context

With `DJANGO_DEBUG=False` — the default of both example settings files — Django writes the
details of a server error nowhere unless it is told to. The troubleshooting page said "read
the Terminal", where only the request line with status 500 appeared.

## Decision

`config/settings/base.py` has a `LOGGING` setting for every environment: errors of a request
(`django.request`), security warnings of level ERROR (`django.security`) and errors logged by
the app (`apps.…`) go to the console — the Terminal, `docker compose logs web`, a hosting
service's log — with the traceback, DEBUG on or off. `production.py` adds the other messages
from INFO up, in the same form.

**Never data** (`apps/directory/logs.py: TracebackFormatter`). A logged error holds the time,
the address without its query, the files, lines and functions of the traceback and the kind
of error. It never holds the form that was sent (so no password and no pay), no local
variables, and not the text of a database error: PostgreSQL quotes the row it refused, which
can hold a salary ([D-167](D-167-only-admins-see-or-change-pay.md)). The error of a cause is named by its kind only.

Sending errors anywhere else (an error tracker, email to admins) stays the team's decision
(handover, "NOT DONE": monitoring and logs).

## Consequences

- **Checked by:** [T-364](../testing.md#t-364)
- **Cited in code:** [`apps/directory/logs.py`](../../apps/directory/logs.py), [`config/settings/base.py`](../../config/settings/base.py), [`config/settings/production.py`](../../config/settings/production.py)
- **Related decisions:** [D-167](D-167-only-admins-see-or-change-pay.md), [D-96](D-096-debug-off-for-daily-use.md), [D-173](D-173-refactor-r1-the-code-layout.md)
