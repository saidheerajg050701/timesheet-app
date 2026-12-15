# Employee guide

Everything every employee can do: log in, fill in the weekly timesheet, ask for a change, and
look at your own hours. Managers, payroll staff and HR are employees too, so this applies to
everyone. Other guides: [manager](manager.md), [payroll](payroll.md), [HR admin](hr-admin.md).

## Logging in

- Log in at `/login/` with your **company email** and password.
- **First time?** On the login page choose **Create your login** and type your company email. If
  you are in the company's employee list, an email with a link arrives (it works once, for an
  hour); open it and choose a password (at least 12 characters, not too common or too close to
  your email); you are then logged in. Already have a login? The email says so and points you to
  "Forgot your password?". HR can also send you an **invitation** instead: its link works once,
  for 7 days. Nothing arrives? Check the spelling and the spam folder, or ask HR.
- **Forgot your password?** Use the link on the login page and type your company email. If it has
  an account, an email with a link arrives; it works once, for an hour. Choosing a new password
  logs you out everywhere else. No email? Check the spelling, or ask HR to reset it.
- **Five wrong passwords lock the login for 15 minutes** where they were typed. Reset your
  password by email, or ask HR to clear the lockout.
- **You are logged out after 30 minutes without activity**, and 12 hours after logging in. Two
  minutes before, a message asks if you are still there: choose **Stay logged in**. Your open
  week saves itself then. Hours that couldn't be saved yet (half a time slot, say) are offered
  back when you log in again in the same browser tab: **Restore them** or **Discard**.
- Your menu is the **sidebar** on the left (on a phone: the ☰ button at the top left):
  **Dashboard**, **Timesheets**, **Requests** and **Project hours** under Reports. Your name at
  the top right opens **Profile**, the **Theme** (System, Light or Dark — remembered on this
  browser) and **Log out**. The button next to the sidebar shrinks it to icons. Managers
  also see Team and Approvals, payroll staff Payroll, HR Admin.
- **Profile** (`/profile/`) shows your directory details (read-only; HR changes them) and lets
  you change your password.

## Your weekly timesheet

`/timesheets/` lists your recent weeks. A week runs **Sunday to Saturday**.

### The grid
- One row per category, or per **project and task** for Project work; a column per day; a
  **Total worked hours** column and footer. In the current week, **today's column** is
  highlighted and marked "Today".
- **Project work** is always booked to a project **and** one of that project's tasks, e.g.
  "I-4711 Customer Portal · DEV Development", with its **charge code** I-4711-DEV. Project codes
  are the company's own (they are not numbered in order). A project or task still waiting for its
  code shows **Code pending** — the charge code too, e.g. "I-4711 Customer Portal · Data
  migration (Code pending)". Meetings, Training, Other, Break and leave have no project and no
  task.
- Older project work saved before tasks existed shows **"Task not recorded"**: when you save that
  week again, choose a task for the row (⋮ → Change row).

### Adding rows
- **+ Add row** adds a category. Project work also asks for a **project** and then one of its
  active **tasks**. Each category, or project + task, has one row; adding one that is already
  there takes you to its row.
- **Finding a project:** type part of a code or a name ("i-47", "4711", "portal" — any case),
  then click it or use ↑/↓ and Enter; Esc closes the list. With nothing typed you see **Your
  recent projects** (used in the 4 weeks before this week), then all active projects by code
  (Code pending ones last). "No matching project" means nothing fits; inactive projects never
  appear.
- **A project that isn't in the list** (Change 20): the list always ends with **"Not in the
  list?"**.
  - **Add project with code X** appears when what you typed is a valid project code nobody has
    yet (at the start: it begins with I, then letters, digits or dashes). Choose it if you know
    the company's code.
  - **Other – project not in the list** is always there: choose it when you don't know the code.
    The project shows **Code pending** until HR adds the code.
  - Then type the project's **name** (required) and, if you like, a **description**, and press
    **Add project** (or Enter in the name).
  - If projects with a **similar name** exist, or the code is already used, the app shows them
    first: choose **Use …** if it is the same project, or **No, add mine as a new project**.
  - The new project is chosen in the dialog with the usual tasks; pick the task and carry on.
    Everyone can use it right away, and HR is told so they can review it. Your week is saved
    only when you save it, as always.
- **Finding a task:** once the project is chosen, the **Task** box works like the Project box:
  click it to see the project's tasks, or type part of a code or a name ("dev", "testing"), then
  click one or use ↑/↓ and Enter.
- **A task that isn't in the list** (Change 21): the Task list also ends with **"Not in the
  list?"**.
  - **Use SEC Security & Compliance on this project** appears when what you typed is the code of a
    task the company has but this project doesn't list yet. Choose it: the task is allowed on the
    project at once, and HR is told.
  - **Add task with code X** appears when what you typed is a valid task code nobody has yet (at
    the start: 2 to 10 letters or digits, like DM).
  - **Other – task not in the list** is always there: choose it when you don't know the code.
    The task shows **Code pending** until HR adds the code.
  - Then type the task's **name** (required) and, if you like, a **description**, and press
    **Add task** (or Enter in the name).
  - If tasks with a **similar name** exist, or the code is already used, the app shows them first:
    choose **Use …** if it is the same task (if the project doesn't list it yet, it is allowed
    there), or **No, add mine as a new task**.
  - The new task is chosen in the dialog and allowed **on this project**: everyone booking this
    project can use it right away, and HR is told so they can review it. Your week is saved only
    when you save it.

- **Copy last week's rows:** on a week with no rows yet, this button adds the rows you used
  last week (projects with their tasks, Meetings, Break, leave …) with every day empty — you
  enter this week's hours. A project that has been closed since is left out, and the page
  tells you.

### Entering time
- **Click a day** to enter time. Work (Project work, Meetings, Training, Other) and **Break** use
  one or more **time slots**: a start and an end in 15-minute steps, on the same day, not
  overlapping, with an optional reason.
- **Leave** (PTO, Sick, Holiday) is hours only, with an optional reason.
- **Twice in a day** (e.g. 08:00–13:00 and 14:00–17:00 around a Break): click the day again —
  your slots are listed with an empty one ready — or use **+ Add another time slot**. The cell
  then shows e.g. "8.00 · 2 slots".
- A day's work + Break + leave is at most 24 hours.
- **The same hours every day?** Enter one day, open it again and press **Copy to other
  weekdays**. Its time is copied to Monday–Friday. A day is skipped if that row already has
  time there, or if the copy would clash with something else that day (for example a meeting
  at the same time); the line under the grid tells you which days were filled and skipped.
- **On a phone** the grid shows one day at a time: use the **‹ ›** buttons above it to change
  the day. The week's total stays at the top while you scroll.

### Fixing a row
Each row's **⋮** menu:
- **Change row** — another category, project or task; all its slots move (dates, times and
  reasons stay); if the new one already has a row they merge.
- **Delete row** — after a confirmation that shows how many slots and hours.

Both change the grid at once and are kept when you save the week.

### Totals
**Break is unpaid and never counted** in Total worked hours; leave is shown separately. Below the
grid, four tiles show the week at a glance — **Hours worked** (of your expected hours),
**Leave**, **Break (unpaid)** and **Status** — and the day summary shows first start, last end,
hours worked, expected hours, Break and Leave per day. Both update while you type.

After you save or submit, a short message appears at the bottom right of the page; a problem
stays there until you close it.

### Saving and the deadline
- **Your week saves itself.** A moment after you finish a change (for example when you close a
  day), a small note next to the buttons says **Saving…** and then **Saved at 10:42 AM**. If it
  says **Could not save**, it tells you the first problem; press **Save draft** to see every
  problem on its cell. Saving by itself never submits your week.
- **Save draft** still works any time; **Submit** before **Saturday 12:00 noon** company time.
  You may enter the rest of Saturday in advance.
- To submit, the week needs at least one entry, and not only Break.
- After submitting the week is read-only. A week not submitted by the deadline is **locked** and
  counts as **missed** — even if your manager approves it later.
- Only the current week and earlier weeks can be opened.
- Every rule is checked when you save; problems are shown on the cell they belong to. If
  something could not be saved, the page asks before you leave it — by a link or by the
  browser's Back button.
- If your login has run out while the week was open, the page tells you and takes you to the
  login page; after logging in you are back on the same week. Anything typed after the last
  "Saved at …" has to be entered again.

### Keyboard
In the grid, the **arrow keys** move between days and rows, **Home** / **End** jump to the first
/ last day, **Enter** opens the day and **Esc** closes it. Press **?** anywhere (or choose
**Keyboard shortcuts** in the menu under your name) to see the list.

### Search (⌘K or Ctrl+K)
Press **⌘K** (Mac) or **Ctrl+K**, or the **Search** button at the top, and start typing: a page
("requests"), one of your weeks ("oct 11", "draft") or a project ("i-002", "portal"). Use ↑ ↓
and Enter, or click. It only finds what you can already open.

## Asking for a change

On a **submitted, locked or approved** week, **Request change** sends a reason to whoever approves
you (your manager; HR if you have none). `/requests/` lists your requests and their outcome:
- **Rejected** — nothing changes; the handler may add a note.
- **Unlocked** — you can edit and resubmit until the later of 48 hours from the unlock and the
  week's Saturday 12:00. If you don't resubmit in time the week locks again.
- **Edited** — your manager changed the week for you; it is submitted again.

If your manager **rejects** a pay period, both weeks reopen the same way and their comment is
shown on the week.

## Emails you get

Emails are sent only when the app's owner has turned them on (`NOTIFICATIONS_ENABLED`); on this app they stay on this computer (the Terminal or the Mailpit test inbox). Each email greets you by first name, names the week (Sunday – Saturday), gives times in
company time and links straight to the page. They never contain pay.

| Email | When |
|---|---|
| **Reminder: submit your timesheet …** | Friday morning, if you haven't submitted this week yet: the Saturday 12:00 PM deadline and the hours you've entered so far vs expected. At most once a week. |
| **Submitted: your timesheet for …** | right after you submit (or resubmit) a week: hours worked, leave, when, and "Late" if after the deadline |
| **Approved: your pay period …** | your manager approved both weeks: the hours of each week and the total, who and when. If a week was approved although you never submitted it, it says so. |
| **Changes needed: your pay period … was rejected** | your manager rejected the period: their comment and until when you can fix and resubmit each week |
| **Unlocked: your timesheet for … until …** | your manager unlocked a week (your change request or from Approvals): until when it is open, and their note |
| **… edited your timesheet for …** | your manager changed a week for you (Edit directly, or while reviewing it in Approvals): the hours before → after |

Emails go only to company addresses. More: [email testing](../runbooks/email-testing.md).

## Dashboard

The home page (`/`) shows your last 4, 12 or 26 weeks:
- this week's status with a live countdown to Saturday 12:00;
- hours worked per week against expected hours;
- on-time, late and missed weeks; overtime (the same rule as payroll);
- hours by project, by category (Break separately, unpaid), **by task** and **by project + task**
  (charge code, e.g. I-001-DEV; "Task not recorded" is its own line);
- the approval outcome of each pay period.

Every chart also lists its numbers.

## Reports → Project hours

`/reports/project-hours/` shows **your own** hours.
- **Period:** this or last pay period, last 4 or 12 weeks, or your own dates (whole
  Sunday–Saturday weeks, at most 53). **Projects:** type and pick one or more (none = all).
  **Hours:** Approved, Approved + Submitted, or Everything entered.
- It shows project hours, non-project time (Meetings, Training, Other — never filtered by
  project) and total time; by project (with a chart), by task, project × task and by week.
  Break and leave are never counted.
- **Excel** (one tab per section) and **CSV** (one row per entry, without reasons). The filters
  stay in the address, so you can bookmark a report.
