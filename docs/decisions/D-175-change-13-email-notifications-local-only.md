# D-175: Change 13 – email notifications, local only

- **Status:** Accepted
- **Area:** Notifications
- **From:** Change 13 – Email notifications (not committed yet)
- **Recorded:** 2026-11-03

## Context

Until now the app sent no email ("Notifications are OUT of scope for version 1"). Employees
asked for a Friday reminder and a confirmation when they submit; managers wanted to hear when a
week is submitted or resubmitted after an edit; employees wanted to know when their pay period
is approved. The app runs on one Mac, and every demo address is fake but on a domain
(`@yourcompany.com`) that may exist on the internet, so in local use no email may ever leave
the Mac. It affects FR-7, FR-8, FR-9 and FR-14 in the [requirements](../requirements.md) and
the new app in the [architecture](../architecture.md#notifications-email).

## Decision

**One app, `apps/notifications`** (label `notifications`, main database), holds every email
rule, the templates and the log. The timesheet services stay as they were, plus one hook line
each: `approvals.notifications()` imports `notifications/services/events.py` on use (as the
payroll hooks do, because notifications builds on timesheets).

**Nine emails**, each plain text + simple HTML from templates in
`apps/notifications/templates/notifications/email/`, with a first-name greeting, week dates,
company-time times, a link (`SITE_URL` + the page), the footer "This is an automated message
from Timesheets. Please don't reply." and **never pay, rates or costs**:

| Kind | When | To |
|---|---|---|
| REMINDER | Friday (the command or Admin → Send reminders now) | each person who must still submit the current week |
| SUBMITTED | `weeks.save_week(submit=True)` | the employee |
| TEAM_SUBMITTED | the same, first submission | the approver(s) |
| RESUBMITTED | the same, when the week had been reopened by an unlock or a rejection (instead of TEAM_SUBMITTED) | the approver(s): hours before → after per day and row, and the request or rejection it answers |
| APPROVED | `approvals.approve_period` (one approval, bulk, HR for the CEO) | the employee; a locked week approved without a submission says so |
| REJECTED | `approvals.reject_period` | the employee: the comment, each week open until when |
| UNLOCKED | `approvals.unlock_week` (both Unlock buttons) | the employee: open until when, the manager's note |
| CHANGE_REQUEST | `changes.raise_request` | the approver(s) |
| EDITED | `changes.edit_directly`, `changes.edit_for_approval` | the employee: hours before → after |

The approver(s) are `permissions.approvers_for`: the direct manager, or every active admin
(not the person) for someone with no manager — the same rule as `can_approve` (D-11).

**Sending after commit, at most once.** A hook only queues its emails with
`transaction.on_commit(…, robust=True)`; they are built (from the action's own audit row) and
sent after the action has committed, so a failed or rolled-back action sends nothing. Every
email per recipient gets an `EmailLog` row with a fixed, unique **key** (for example
`reminder:EMP-0004:2026-11-01`, `submitted:<audit row>`, `team_submitted:<audit row>:<approver>`):
a key that exists is never sent again, except an attempt that FAILED or was cut off (QUEUED
for over 10 minutes). Each recipient is tried on its own; a mail error is recorded (FAILED,
with the error) and logged, never raised into the action. `EMAIL_TIMEOUT` is 5 seconds.
"Before" for RESUBMITTED is the week as it was reopened: the `before` of the first edit the
employee saved afterwards (D-51), from the audit trail.

**Switches.** `NOTIFICATIONS_ENABLED` (default False) is the master switch. `suppressed()`
turns email off for a block of code: `seed_demo`, `import_employees`, `sync_payroll` and
`build_registers` run inside it; migrations call no services; tests run with mail off
(`config/settings/test.py`) unless they use the `mail_on` fixture (Django's in-memory mailbox).

**Safety.** (1) Only addresses ending in `COMPANY_EMAIL_DOMAIN`, of ACTIVE employees, are
emailed; others are SKIPPED. (2) While `EMAIL_LOCAL_ONLY` is on (base, local and test
settings; `production.py` turns it off) mail may go only to the console (the default:
printed in the Terminal), Django's test mailbox, a file, nowhere, or SMTP on
`localhost`/`127.0.0.1` (Mailpit) — any other backend or host is refused unless
`EMAIL_ALLOW_EXTERNAL=True`: by system check **notifications.E001**, which stops `runserver`
and every command, and again just before each send. `REMINDER_AUDIENCE` must be
`unsubmitted` or `all` (**notifications.E002**).

**The reminder.** `manage.py send_timesheet_reminders [--dry-run] [--now "YYYY-MM-DD HH:MM"]
[--scheduled]` reminds, for the current week and only before its Saturday 12:00 deadline,
every ACTIVE employee with a login account who is employed on at least one weekday of it (the
missed-week rule, D-75) and hasn't submitted it (Not started, Draft, Reopened) — or, with
`REMINDER_AUDIENCE=all`, everyone who must submit it. People with no login account are logged
as SKIPPED. `--dry-run` sends and records nothing; `--scheduled` sends only from Friday
`REMINDER_TIME` (09:00) until the deadline, so a Mac that slept through 09:00 catches up and one
that wakes on Monday reminds nobody about the new week. Each real run writes one audit row,
action **NOTIFY** (new; migration `audit/0003_notify_action`), entity `EmailReminders`, with
the counts (system actor `notifications`, or the admin who pressed the button).
`scripts/launchd/com.timesheet.reminders.plist` runs it every Friday at 09:00 through
`/bin/zsh -lc` and `uv` in `~/Documents/timesheet-app`; the owner installs it (README).
`make reminders-dry-run`, `make reminders`.

**Admin** (directory admins, e.g. HR): Timesheets Admin → Email log is read-only
(`ViewOnlyAdmin`: filter by kind, status, date; search by recipient), with **Send reminders
now** (the dry-run list, then Send: the same service and once-per-week rule, audited) and
**Preview emails** (each email with made-up names; nothing saved or sent).

## Consequences

- **Checked by:** [T-271](../testing.md#t-271), [T-272](../testing.md#t-272), [T-273](../testing.md#t-273), [T-274](../testing.md#t-274), [T-275](../testing.md#t-275), [T-276](../testing.md#t-276), [T-277](../testing.md#t-277), [T-278](../testing.md#t-278), [T-279](../testing.md#t-279), [T-280](../testing.md#t-280), [T-281](../testing.md#t-281), [T-282](../testing.md#t-282), [T-283](../testing.md#t-283), [T-284](../testing.md#t-284), [T-285](../testing.md#t-285), [T-286](../testing.md#t-286), [T-287](../testing.md#t-287), [T-288](../testing.md#t-288), [T-289](../testing.md#t-289), [T-290](../testing.md#t-290), [T-291](../testing.md#t-291), [T-292](../testing.md#t-292), [T-293](../testing.md#t-293), [T-294](../testing.md#t-294), [T-295](../testing.md#t-295)
- **Cited in code:** [`apps/audit/models.py`](../../apps/audit/models.py), [`apps/directory/management/commands/import_employees.py`](../../apps/directory/management/commands/import_employees.py), [`apps/directory/management/commands/seed_demo.py`](../../apps/directory/management/commands/seed_demo.py), [`apps/directory/services/permissions.py`](../../apps/directory/services/permissions.py), [`apps/notifications/admin.py`](../../apps/notifications/admin.py), [`apps/notifications/checks.py`](../../apps/notifications/checks.py), [`apps/notifications/management/commands/send_timesheet_reminders.py`](../../apps/notifications/management/commands/send_timesheet_reminders.py), [`apps/notifications/models.py`](../../apps/notifications/models.py), [`apps/notifications/services/changes.py`](../../apps/notifications/services/changes.py), [`apps/notifications/services/events.py`](../../apps/notifications/services/events.py), [`apps/notifications/services/messages.py`](../../apps/notifications/services/messages.py), [`apps/notifications/services/previews.py`](../../apps/notifications/services/previews.py), [`apps/notifications/services/reminders.py`](../../apps/notifications/services/reminders.py), [`apps/notifications/services/safety.py`](../../apps/notifications/services/safety.py), [`apps/notifications/services/send.py`](../../apps/notifications/services/send.py), [`apps/notifications/services/switch.py`](../../apps/notifications/services/switch.py), [`apps/payroll/management/commands/build_registers.py`](../../apps/payroll/management/commands/build_registers.py), [`apps/payroll/management/commands/sync_payroll.py`](../../apps/payroll/management/commands/sync_payroll.py), [`apps/timesheets/services/approvals.py`](../../apps/timesheets/services/approvals.py), [`config/settings/base.py`](../../config/settings/base.py), [`config/settings/production.py`](../../config/settings/production.py), [`config/settings/test.py`](../../config/settings/test.py), [`scripts/launchd/com.timesheet.reminders.plist`](../../scripts/launchd/com.timesheet.reminders.plist), [`tests/conftest.py`](../../tests/conftest.py)
