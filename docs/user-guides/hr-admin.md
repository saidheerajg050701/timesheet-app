# HR admin guide

Directory admins (the `is_admin` flag) manage the company in **Admin** (`/admin/`); everyone else
gets "Not allowed". Admins also see everyone in **Team** and **Reports**, and approve people who
have no manager (e.g. the CEO) — see the [manager guide](manager.md). Every change you make is
written to the audit log with your name. Nothing can be deleted: deactivate instead.

## Employees

**Admin → Directory → Employees.**
- **Add / edit** an employee: code, email, names, job title, team, manager, location, hire date,
  expected weekly hours, and the **Payroll** and **Admin** flags. These two roles are given
  **only here**, never by an imported file; each change is in the audit log. The person's login
  follows the directory: email, admin rights and active status are kept in step on every save.
- **Deactivate / Reactivate:** select people in the list and choose the action. Deactivate asks
  for the end date — the last working day, today by default — and logs the person out. Their
  history stays, and their submitted weeks can still be approved and paid. Hours they entered
  **after** that day stay saved but count nowhere (not in totals, approvals, payroll or reports);
  if they were already paid, payroll gets a correction in the next register. Reactivate makes
  them count again.
- **Hours after last working day** (on the employee list): everyone with such hours — their last
  day, the days, the hours and the week's status. The person's page says it too.
- **Reset password** (on the employee's page): type a temporary password; the person must choose
  a new one at their next login. Any login lockout is cleared. (People can also help
  themselves with "Forgot your password?" on the login page.)
- **Clear lockout** (on the employee's page, shown after wrong passwords): the person can try
  again at once. For a whole network address: **Admin → Axes → Access attempts**, filter by the
  address, select, **Clear selected lockouts**. Both are audited.
- **Data uploads** (Change 22; in the Admin header, and on the employee list): keep the data up
  to date with files. A card for each kind — **Teams, People, Projects, Tasks, Pay** — shows its last
  upload, with **Upload**, **Download current data** (an Excel file in exactly the upload's
  columns: change it, upload it back) and an empty template. **Every file can be your company's
  own**: when a column isn't known you choose which column holds what (name, user ID, email,
  start date …); the app remembers it for the next file of that kind, splits full names, reads
  the usual date formats and asks when a date like 03/04/2026 could mean two days. A file whose
  columns are all known goes straight to the check; **Change column matching** opens the choice
  again. You always see a summary — who is new, who changes, who leaves now or later, who is in
  the app but not in the file — or the errors with line numbers, before anything changes. **Big
  changes warn** (more than 10 % of people ending, a manager left with nobody, a project or task
  with hours closed, many codes changing): tick **I have checked this** to import. **Upload
  history** lists every upload — who, when, the file, added / updated / ended / refused — and
  keeps the file for 30 days. A file never gives anyone the HR admin or payroll role. The guide
  for every case: **How to keep the data up to date** on the page
  ([maintaining the data](../runbooks/maintaining-data.md)); the first load:
  [real data import](../runbooks/real-data-import.md).
- **Export CSV** (on the employee list): the employees in the current filter. You can edit the file
  and import it again.
- To give an existing directory admin their first login from Terminal:
  `uv run python manage.py createsuperuser` (asks for the employee code, e.g. EMP-0007). In an app
  with no active HR admin yet, it makes that person the first one (audited).

## Logins and invitations

Employees **create their own login**: on the login page, **Create your login** emails a link to
their company address — only if they are an active employee here without a login; the page says
the same to everybody. You don't need to do anything. When a login is created for someone with
the **HR admin** or **payroll** role, every other HR admin gets an email "New Timesheets login with
the … role": if you didn't expect it, open their page and deactivate them or take the role away.
Every request and link is in the audit log (LoginRequest, LoginLink).

**Invitations** are the extra option, e.g. for someone who can't find the page: an email to the
employee's company address with a personal link that works once, for 7 days; it names no role and
no pay.
- **One person:** their page → **Send invitation**. In **Team**, the page of someone without an
  account shows "no login account yet" with the same link.
- **Several:** select them in the employee list → action **Send an invitation**.
- **Everyone without an account:** employee list → **Invite everyone without an account**. You
  first see who gets one, who already has one open, and who can't get one and why. At most 100
  are sent per click; choose it again for the rest.
- **Admin → Directory → Invitations** lists them all: **Pending**, **Used**, **Expired** or
  **Revoked**. Select and choose **Send a new invitation** (the old link stops working) or
  **Revoke**. "Email: failed" means the mail server refused it: send it again.
- "Email is off" means the app can't send email here: see [email testing](../runbooks/email-testing.md).
- An invitation also stops working when you deactivate the person or change their email address.

## Employee pay (admins only)

On an employee's page, **Pay** shows the current pay and the history.
- **Add pay change:** **Salaried** (annual salary; the hourly rate is suggested as salary ÷ 2,080
  — use it or type your own) or **Hourly** (hourly rate), from an **effective date**.
- A change is always a **new record**, so earlier project costs keep their rate. A date in the
  past re-prices work from that day; the same date again corrects the earlier record. Every
  change is audited.
- **Data uploads → Pay** (columns `employee_code`, `pay_type`, `annual_salary`, `hourly_rate`,
  `effective_from`): checked first with a summary; any error means nothing is imported; it only
  ever adds records. **Download current data** gives one line per person and date (the pay that
  stands); **Export pay CSV** on the employee list gives the whole history. Both downloads, and
  opening a kept pay file in Upload history, are recorded in Pay views.
- Pay is never in the normal employee CSV, on anyone's Profile, or visible to managers and
  payroll (they see hourly rates and costs in Project budget, never salaries).
- Someone listed under **Rate missing** in Project budget has no pay record for those days: add
  one here.

## Who viewed pay

**Admin → Audit → Pay views** lists everyone who looked at pay, costs or payroll hours: the
time, the person, **what** they opened (an employee's pay, Project budget, a payroll register, a
download …) and **whose** it was — one employee, or the people, projects and pay period. It never
shows an amount. Each page opened and each file downloaded is one line; opening it again is
another.
- **Find** the views of one person's pay: type the employee's name or ID in the search box. (The
  search also finds views *by* that person.) **Filter** by viewer, by what was opened, by date.
- Views of "Everyone" or "Own team" include that person too: filter by what, then look at the period.
- Your own views are in it as well: opening an employee's page in the Admin counts, because it
  shows their current pay. Looking at this list doesn't.
- Nobody can change or delete a line, and only HR admins can read it.

## Teams

**Admin → Directory → Teams:** add and edit teams (name and department).

## Projects, tasks and budgets

**Admin → Projects.**
- **Projects:** you type the **company's code** (e.g. I-4711) and the name. Capitals and spaces
  don't matter (i-4711 is I-4711); two projects never share a code; a new code must fit the
  company's format (at the start: I, then letters, digits or dashes, at most 20 characters — the
  owner changes this with the settings `PROJECT_CODE_PATTERN` and `PROJECT_CODE_FORMAT`). Leave
  the code empty when you don't know it yet: the project shows **Code pending** everywhere until
  you set it. You may set or correct a code later; every change is in the audit log. Lists are
  sorted by code, Code pending last. Clear **Active** to close a project — inactive projects
  can't be booked.
- **Projects to review** (the link on the Projects list, with how many are waiting): projects
  employees added while entering a timesheet that you haven't reviewed yet, and every project
  still with Code pending. It shows who added it, when, the hours logged on it and how many
  people. Per project:
  - **Set code / Edit:** the project's page — set or correct the code, rename it, add a budget,
    or clear Active to close it.
  - **Mark reviewed** when it is right. A Code pending project stays on the list until it has a
    code.
  - **Merge into…** when it is a duplicate: choose the project it really is and press **Show
    what moves** (entries, hours, people, weeks and the tasks that project will also allow), then
    **Merge**. Its time entries move there; nothing else changes — hours, approvals, pay and
    payroll registers stay as they are. The duplicate is closed and its code freed, so you can
    give that code to the right project. The merge is in the audit log.
- **Email:** each HR admin with a login gets "New project to review" when someone adds a
  project (when email is on; the owner can switch it off with `NOTIFY_HR_OF_NEW_PROJECTS`). A
  limit of projects per person per day can be switched on with `PROJECT_ADDS_PER_DAY` (empty or
  0 = no limit, the start).
- **Allowed tasks** on a project: tick the tasks people may book to it (a new project starts with
  the **standard** tasks ticked, see Tasks below). Removing or deactivating a task that saved
  entries use is allowed: those entries keep it, you get a note saying how many, and open weeks
  must choose another task when they are saved again.
- **Budget** (USD; empty = No budget set) and **Costs count from** (empty = all time) on a
  project's page; changes are audited.
- **Tasks** (Change 21): code, name, description, active, **standard**, sort order. The code is
  the **company's**, like a project's: capitals and spaces don't matter (dm is DM), two tasks
  never share one, and a new code must fit the company's format (at the start: 2 to 10 letters or
  digits — the owner changes it with `TASK_CODE_PATTERN` and `TASK_CODE_FORMAT`). Leave it empty
  when you don't know it: the task shows **Code pending** everywhere (its charge code too) until
  you set it. You may set, correct or clear a code later; every entry keeps its task, and every
  change is in the audit log. **Standard** tasks are the ones every new project starts with (in
  Admin, in a projects file, or a project an employee adds); the nine tasks you started with are
  standard. Clear *Active* instead of deleting. The page shows how many saved entries use the task.
- **Tasks to review** (the link on the Tasks list, with how many are waiting): tasks employees
  added while entering a timesheet that you haven't reviewed yet, and every task still with Code
  pending. A task an employee adds is allowed **only on the project they added it on** and is not
  standard. The list shows who added it, when, on which project, where it is allowed, the hours
  logged on it and how many people. Per task:
  - **Set code / Edit:** the task's page — set or correct the code, rename it, or clear Active to
    close it.
  - **Mark reviewed** when it is right. A Code pending task stays on the list until it has a code.
  - **Make available on all projects:** shows which projects will also allow it, then puts it on
    every active project **and** on the standard list, so projects added later get it too.
  - **Merge into…** when it is a duplicate: choose the task it really is and press **Show what
    moves** (entries, hours, people, weeks and the projects that will also allow it), then
    **Merge**. Its time entries move there; nothing else changes — hours, approvals, pay and
    payroll registers stay as they are. Every project that allowed the duplicate also allows the
    task you chose; the duplicate is closed, leaves the projects' lists, and its code is freed.
    The merge is in the audit log.
  - An employee may also **use an existing task on their project** when the project doesn't list
    it yet (for example SEC on I-4711): it is allowed there at once and you get an email "Task now
    allowed on …". If it shouldn't be booked there, untick it on the project's page.
- **Email:** each HR admin with a login gets "New task to review" when someone adds a task, and
  "Task now allowed on …" when someone uses an existing task on their project (when email is on;
  the owner can switch it off with `NOTIFY_HR_OF_NEW_TASKS`). A limit of new tasks per person per
  day can be switched on with `TASK_ADDS_PER_DAY` (empty or 0 = no limit, the start).

## Pending approvals

**Pending approvals** in the Admin header: which managers still have people to approve in a pay
period, and why (read only; also available to payroll staff).

## Email log and reminders

**Admin → Notifications → Email logs** lists every email the app sent, skipped or failed to send:
kind, recipient, subject, status and why (e.g. "No login account.", "Not a company address",
"Connection refused" when the test inbox isn't running). Filter by kind and status, search by
recipient. It is read-only: nothing can be added, changed or deleted.
- **Send reminders now** shows who would get this week's Friday reminder, then sends it. Each
  person gets it at most once a week, however often it is sent; the run is recorded in the audit
  log with your name.
- **Preview emails** shows every email filled with made-up names; nothing is saved or sent.

As an admin you also get the approver's emails for people with no manager (e.g. the CEO), see
the [manager guide](manager.md#emails-you-get). Setting email up and testing it:
[email testing](../runbooks/email-testing.md).

## Style guide

**Admin → Style guide** in the sidebar (`/styleguide/`, admins only) shows the app's design
system: every colour, text size, icon, component and status badge, in the light and the dark
theme. It is the reference when someone changes how the app looks; nothing can be changed there.

The **Admin site** itself has the same colours and font as the app and follows the theme you
chose in the app (your name at the top right → Theme); it has no theme button of its own.

## Read-only records

Timesheets, period approvals, change requests, payroll records and the **audit log** can be
looked at in Admin but not changed there. Timesheets change only through the app's own pages
(change requests and Approvals), so every rule and audit row applies.

## Search (⌘K or Ctrl+K)

As an admin, the search (**⌘K** / **Ctrl+K**, or the **Search** button at the top) finds every employee by name or Employee ID and opens their Team page; it also finds pages, your own weeks and projects.
