# Email testing with Mailpit

The app can send nine emails ([D-175](../decisions/D-175-change-13-email-notifications-local-only.md)).
On this Mac they go **only** to the Terminal (the default) or to **Mailpit**, a small program
that pretends to be a mail server on your Mac, keeps every message and shows it in your browser.
Mailpit never passes mail on, so nothing reaches the fake demo addresses.

| Email | Sent when | To |
|---|---|---|
| Friday reminder | Friday from 09:00 (the schedule), `make reminders`, or Admin → Email log → Send reminders now | everyone who hasn't submitted this week yet |
| Submitted | an employee submits a week | the employee |
| Team member submitted | the same | their manager (HR and the other admins for someone with no manager, e.g. the CEO) |
| Edited and resubmitted | a week unlocked or rejected is submitted again | the manager: what changed, and the request or comment it answers |
| Pay period approved | the manager approves (also bulk approve, HR for the CEO) | the employee |
| Pay period rejected | the manager rejects, with a comment | the employee |
| Week unlocked | the manager unlocks a week (change request or Approvals) | the employee |
| Change request raised | an employee asks for a change | the manager |
| Edited by the manager | the manager uses Edit directly, or edits a week in Approvals | the employee |

> **In Docker** there is nothing to install or set: notifications are on, and every email is
> in the Mailpit container's inbox at http://127.0.0.1:8025 ([Docker runbook](docker.md)).
> Steps 1 and 2 below are for the way without Docker.

## Safety, in one paragraph

Only addresses ending in `COMPANY_EMAIL_DOMAIN` (`@yourcompany.com`) are emailed, and only to
active employees. That domain may really exist on the internet, so on this Mac the app also
**refuses any mail server other than `localhost` or `127.0.0.1`**: with anything else,
`runserver` stops with error `notifications.E001`, and every send is checked again. The one
way around it is `EMAIL_ALLOW_EXTERNAL=True` in `.env`, which you should **never** set here.
Nothing is sent at all until `NOTIFICATIONS_ENABLED=True`. `seed_demo`, `import_employees`,
`sync_payroll` and `build_registers` never send email.

## 1. Install and start Mailpit (once)

```bash
brew install mailpit
mailpit                      # leave this Terminal window open; Control + C stops it
```
✅ It prints that it listens for SMTP on `0.0.0.0:1025` and serves the web UI on
`0.0.0.0:8025`. Open **http://localhost:8025**: an empty inbox.

## 2. Point the app at Mailpit

Stop the app (Control + C), open `.env` (`open -e .env`) and add these four lines, or change
them if you already copied them from `.env.example`:
```
NOTIFICATIONS_ENABLED=True
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=localhost
EMAIL_PORT=1025
```
Then:
```bash
uv run python manage.py check          # ✅ "System check identified no issues"
make run                               # http://127.0.0.1:8000
```
To go back to "printed in the Terminal" later, set `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend`;
to switch email off, `NOTIFICATIONS_ENABLED=False`.

## 3. Produce every email

Use the demo logins with your `DEMO_PASSWORD` ([demo data](demo-data.md#logins)). After each
step, look at http://localhost:8025. Each email has a plain-text and an HTML version (Mailpit's
**Text** and **HTML** tabs); the link in it opens the right page.

1. **Friday reminder.** In a second Terminal window, in the app folder:
   ```bash
   make reminders-dry-run                                              # who would get it; sends nothing
   uv run python manage.py send_timesheet_reminders --now "YYYY-MM-DD 09:00"   # put in this week's Friday: the week reminded about is the one of this date
   ```
   ✅ One "Reminder: submit your timesheet for …" per person who hasn't submitted this week
   (demo people without a login are listed as *skipped*). Run the same line again: ✅ "already
   sent" — nobody gets it twice in one week. *Use the Friday of the current week; it counts as
   this week's reminder, so the real Friday run won't send it again.*
2. **Submitted + Team member submitted.** Log in as `dev2@yourcompany.com` (Sara Ng) →
   Timesheets → this week → enter hours on a day → **Submit**. ✅ "Submitted: your timesheet for …"
   to Sara and "Sara Ng submitted the timesheet for …" to Priya Shah (`eng.manager@`).
3. **Change request raised.** Still as Sara, open last week (already submitted) → **Request
   change** → write a reason → **Send to my manager**. ✅ "Sara Ng asked for a change to the week
   of …" to Priya.
4. **Week unlocked.** Log in as `eng.manager@yourcompany.com` (Priya) → **Change requests** →
   open Sara's request → write a note → **Unlock for employee**. ✅ "Unlocked: your timesheet for … until …"
   to Sara, with her reason and Priya's note.
5. **Edited and resubmitted.** As Sara, open that week, change some hours → **Submit**.
   ✅ "Submitted" to Sara (it says *resubmitted*) and "Sara Ng edited and resubmitted the
   timesheet for …" to Priya: hours before → after per day and per row, and the request it answers.
6. **Edited by the manager.** As `dev1@yourcompany.com` (John Kim), request a change to last
   week. As Priya: **Change requests** → John's request → **Edit directly** → change an hour →
   **Save and submit for the employee**. ✅ "Priya Shah edited your timesheet for …" to John, with before → after.
7. **Pay period approved.** As Priya → **Approvals** → the most recent finished pay period →
   open a person whose weeks are all submitted → **Approve both weeks**. ✅ "Approved: your pay
   period …" to that person: both weeks, the total, who approved and when. (A locked week
   approved through the confirmation says "You didn't submit this week".)
8. **Pay period rejected.** In the same period, open another person → write a comment →
   **Reject**. ✅ "Changes needed: your pay period … was rejected" to them, with the comment and
   until when each week is open. If they resubmit, Priya gets "edited and resubmitted",
   answering the rejection.

9. **Invitation.** As `hr@` → **Admin** → Employees → Ravi Kumar (`qa1@`) → **Send invitation**.
   ✅ "Your invitation to Timesheets" to him. Open its link in a private window, choose a password:
   ✅ "Welcome, Ravi!". Open the link again: ✅ "This link no longer works".
10. **Password reset.** Log out → **Forgot your password?** → `dev2@yourcompany.com`. ✅ "Reset your
    Timesheets password" to Sara; its link works once, for an hour. Try `nobody@yourcompany.com`:
    ✅ the same answer on the page, and no email.
11. **Create your login.** Log out → **Create your login** → `ops1@yourcompany.com`. ✅ "Create your
    Timesheets login" to him; its link leads to choosing a password and into the app. Try
    `dev1@yourcompany.com`: ✅ the same answer, and "You already have a Timesheets login" to John.
    Try `nobody@yourcompany.com`: ✅ the same answer, and no email.
12. **New login with a role.** As `hr@` give `ops2@` the **Payroll** role on her page, log out, and
    create her login as in step 11. ✅ "New Timesheets login with the Payroll role: …" to the other
    HR admins with a login (`hr@`, `ceo@`), naming her and the role — no pay.
13. **New project to review.** As `dev1@` open this week → **+ Add row** → Project work → type
    `i-7781` → **Add project with code I-7781** → name "Warehouse check" → **Add project**.
    ✅ "New project to review: Warehouse check" to the HR admins with a login, naming John, the
    code and the link to Projects to review — no pay. (Off with `NOTIFY_HR_OF_NEW_PROJECTS=False`.)
14. **New task to review.** Still as `dev1@`, in the same dialog choose the project, type `dm` in
    the **Task** box → **Add task with code DM** → name "Data migration" → **Add task**.
    ✅ "New task to review: Data migration" to the HR admins with a login, naming John, the code,
    the project and the link to Tasks to review — no pay. Then type `sec` in the Task box of a
    project that doesn't list SEC → **Use SEC Security & Compliance on this project**: ✅ "Task
    now allowed on …". (Off with `NOTIFY_HR_OF_NEW_TASKS=False`.)

That is all of them. Repeat any step: an action that is refused or fails sends nothing; refreshing
a page never sends anything.

## 4. See the log, send reminders, preview

Log in as `hr@yourcompany.com` → **Admin** → **Notifications → Email logs**:
- every email with its kind, recipient, subject and status — **SENT**, **SKIPPED** (with why:
  no login account, not a company address, inactive) or **FAILED** (with the error, e.g.
  Mailpit not running). Read-only: nothing can be added, changed or deleted.
- **Send reminders now**: the list of who would get this week's reminder, then a Send button.
  Same once-per-week rule; recorded in the audit log with your name.
- **Preview emails**: every email filled with made-up names — nothing is saved or sent.

## The Friday schedule (optional)

`scripts/launchd/com.timesheet.reminders.plist` asks macOS to run the reminder every **Friday
at 09:00** while you are logged in. If the Mac is asleep or off at 09:00, macOS runs it when it
wakes; it still sends only until the Saturday 12:00 PM deadline. The install, check, run-once
and remove commands are in the [README](../../README.md#the-friday-schedule).
If you change `REMINDER_TIME` in `.env`, change `Hour` and `Minute` in the plist file too.

## If something is wrong

| You see | Do this |
|---|---|
| Nothing in Mailpit, nothing in the Terminal | `NOTIFICATIONS_ENABLED=True` in `.env`, then restart the app |
| The email is printed in the Terminal instead of Mailpit | `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend` in `.env`, restart |
| Email log status **FAILED**, "Connection refused" | Mailpit isn't running: start `mailpit`. The action itself was saved; a reminder can be sent again (`make reminders`) |
| `runserver` stops with **notifications.E001** | `EMAIL_HOST` isn't this Mac: set `EMAIL_HOST=localhost` |
| **notifications.E002** | `REMINDER_AUDIENCE` must be `unsubmitted` or `all` |
| Status **SKIPPED**, "No login account." | the person hasn't signed up yet; they get reminders once they have |
| `~/Library/Logs/timesheet-reminders.log` says `uv: command not found` | the schedule's shell can't find uv: run `which uv` and make sure that folder is on your `PATH` in `~/.zprofile` |
