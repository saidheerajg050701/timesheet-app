# Loading the company's own data

How to put real teams, employees, projects, tasks and pay into the app from files, and how to check
the result ([D-203](../decisions/D-203-change-16-real-data-import.md)). For HR admins and the team that prepares the files. Since
Change 22 every file is uploaded on **Admin → Data uploads**; keeping the data up to date afterwards
is in [Maintaining the data](maintaining-data.md).

> **Before you start:** [handover → Before real data](../handover.md#before-real-data) must be done, and the app must
> run on its own, empty databases. Real data never goes next to the demo company: the import pages
> warn when they see it, and `seed_demo` refuses to run once there is any data.
>
> Files with real people or pay are private. Keep them out of the project folder (Git ignores
> CSV and Excel files there, and the commit check refuses them), and delete them when you are done.

## In short

| Step | What | Where |
|---|---|---|
| 0 | The first HR admin | Terminal, once |
| 1 | Teams (can be skipped, see below) | Admin → **Data uploads** → Teams |
| 2 | Employees (People), with team and manager | Data uploads → People |
| 3 | Projects, with budget and allowed tasks | Data uploads → Projects |
| 4 | Tasks (only if you have tasks of your own) | Data uploads → Tasks |
| 5 | Pay | Data uploads → Pay |
| 6 | Check the result | this page, below |
| 7 | Logins: people create their own (or you invite them) | Admin → Employees → **Invite everyone without an account** |

The order matters: each file builds on the one before.

**Every file works the same way:** choose it → **Check file** → (if a column isn't known: say which
column holds what) → the app shows every problem with its line, or what it would create and
change, and what is big about it → **Confirm import** (with **I have checked this** ticked when it
warns). Until you confirm, nothing is saved. One problem means nothing of that file is imported.
Importing the same file again is safe: it updates and never adds twice. Every upload is in the
**Upload history**.

## Mapping your export to the columns

**Every file may keep your company's own column names** (Change 22, D-229): after the upload you
say which column holds what, and the app remembers it for the next file of that kind. A file whose
columns all have the names below — like **Download current data** gives — goes straight to the
check. Templates with made-up rows are on each card (Excel or CSV) and in `data/import-templates/`.

- **The first line holds the column names.** The order doesn't matter, nor do capitals, spaces and
  hyphens: "Employee Code", "employee-code" and `employee_code` are the same.
- **Extra columns are ignored** (set to *Ignore* when you match the columns). The preview lists
  them.
- **A missing optional column changes nothing** for what already exists; new entries get the usual
  start value. The preview lists those, too. **An empty cell** empties the value, unless the
  table says otherwise.
- **Dates** may be written like `2026-01-31`, `31/01/2026`, `Jan 31, 2026` or as real date cells
  in Excel. When a column only has dates like `01/02/2026`, which can mean two different days, the
  app asks whether the day or the month comes first.
- **true / false** can also be yes / no or 1 / 0.
- **CSV** must be saved as *CSV UTF-8*; `,` and `;` both work. **Excel** must be `.xlsx`; only the
  first sheet is read. In Excel, format IDs as *Text* before typing, or `0042` becomes `42`.
- At most 1 MB and 20,000 lines per file. Split a larger one; the order of the parts doesn't matter
  except that a manager must be in the same part or already in the app.

### 1. Teams

Skip this file if your employees file has the columns `team` and `department`: new teams are then
added from there.

<!-- columns: teams -->
| Column | Needed | Meaning |
|---|---|---|
| `team` | **required** | The team's name. A team with this name is updated, a new name is added. |
| `department` | **required** | The department the team belongs to. |
<!-- end -->

### 2. Employees

**Your company's own file works as it is** ([D-210](../decisions/D-210-change-18-the-company-file-as-it-is.md)). After the upload the page shows every column of
your file with its first values; choose for each which field it holds, or *Ignore*:

| Field | Needed | From a column such as |
|---|---|---|
| Full name — or First name and Last name | **required** | "Name" ("Ada Example", "Example, Ada") |
| User ID (employee code) | **required** | "User ID", "Employee ID" |
| Email | **required** | "E-mail" |
| Start date (working from) | **required** | "Working from", "Start date" |
| Manager's user ID, Team, Department, Job title, End date, Status, Work location, Weekly hours | optional | "Reports to", "Dept", "Title", "Leaving date", "Employment status", "Office" |

- The page proposes a choice from the usual names and from **your last import**: the matching
  is saved when you confirm and offered next time; change it whenever a column moves.
- A **full name** is split: "Last, First" by the comma; otherwise the last word is the last name,
  with "van", "de", "von", "da", "del" … before it and "Jr.", "III" … after it. Check the split in
  the preview (*How the full names were split*). One word alone is refused.
- **Dates** may be Excel dates or written like 2026-04-03, 3/4/2026, 3.4.2026, 3 Apr 2026 or
  April 3, 2026. When the file never shows whether the day or the month comes first (all like
  03/04/2026) the page **asks** you once, and remembers.
- **Roles are never taken from a file** ([D-211](../decisions/D-211-change-18-roles-never-from-a-file.md)): columns like "is admin" or "payroll" are ignored and
  named. HR admin and payroll are set on each person's page in Admin → Employees.
- **Leavers** ([D-212](../decisions/D-212-change-18-leavers-from-a-file.md)): an end date that has passed ends employment now (inactive, logged out), with
  the checks of Admin → Deactivate; a future one keeps the person active until then ("leaving
  later" in the preview). A status column may say active (employed, current) or inactive
  (terminated, left, leaver, resigned, retired, former). Someone **in the app but not in the file**
  is listed in the preview and left alone: decide in Admin → Employees.
- Hours someone entered **after their last working day** are kept but stop counting; the preview
  lists whose ([D-213](../decisions/D-213-change-18-hours-after-the-last-working-day.md)).
- A made-up example with other column names is on the page (*An example with other column
  names*: Excel, CSV) and in `data/import-examples/`.

Someone is found by the user ID. Nobody is ever deleted. The template on the page and the
terminal (`import_employees`) use these names:

<!-- columns: employees -->
| Column | Needed | Meaning |
|---|---|---|
| `employee_code` | **required** | The employee's ID, up to 20 characters. Never change it later. |
| `email` | **required** | The company address (it must end in `COMPANY_EMAIL_DOMAIN`); unique. They log in with it and get their invitation there. |
| `first_name` | **required** | |
| `last_name` | **required** | |
| `hire_date` | **required** | The first working day. Weeks before it aren't expected, and pay can't start before it. |
| `job_title` | optional | Empty for someone new: none yet. |
| `team` | optional | The team's name, spelled the same everywhere; empty = no team. |
| `department` | optional | The team's department. Needed only for a team the app doesn't have yet. |
| `manager_code` | optional | The manager's `employee_code`, in this file (before or after) or in the app; empty = no manager: HR then approves their time. |
| `location` | optional | |
| `end_date` | optional | The last working day. Passed: employment ends now; future: active until then; empty = none. |
| `expected_weekly_hours` | optional | 0.25 to 80 in quarter hours, e.g. 37.5; empty = 40 for someone new, unchanged for someone who exists. |
| `status` | optional | Active (employed, current) or inactive (terminated, left, leaver, resigned, retired, former); empty = active. |
<!-- end -->

The app refuses: an unknown manager, a manager who is inactive, a loop (A manages B manages A), an ID
or address twice, an address of another domain, a start date after the person's first hours, and
a file that would leave no active HR admin or end your own employment.

### 3. Projects

The `code` column holds the **company's own code** (Change 20, D-221), like `I-4711`. Capitals and
spaces don't matter (`i-4711` is the same code), and two projects never share one. A code typed
from now on must fit the company's format (setting `PROJECT_CODE_FORMAT`; at the start: "I", then
letters, digits or dashes, at most 20 characters). A project without a code shows **Code pending**
until HR sets it.

- A line whose code exists **updates** that project (also its name).
- A line with a **new** code adds the project with that code, or gives the code to the one project
  of that name that is still Code pending (an easy way to fill in codes for projects employees
  added).
- A line **without** a code updates the project of that name, or adds a new one with Code pending.

<!-- columns: projects -->
| Column | Needed | Meaning |
|---|---|---|
| `name` | **required** | Up to 120 characters. Without a code, a project with this name is updated and a new name is added with Code pending. |
| `code` | optional | The company's code, like `I-4711`. An existing code updates that project; a new one adds the project (or gives the code to the Code pending project of this name). |
| `active` | optional | true or false; empty = true. People can book time only on active projects. |
| `budget` | optional | In USD, like 25000; empty = no budget. |
| `costs_from` | optional | Costs count from this date; empty = all time. |
| `allowed_tasks` | optional | Task codes like `DEV;TST` (capitals and spaces don't matter). Empty = the **standard** tasks for a new project, unchanged for one that exists. A task still **Code pending** can't be named here: it stays allowed on the project. |
<!-- end -->

The task codes are in Admin → Projects → Tasks (PLN, DES, DEV, TST, REL, SUP, SEC, DOC, MTG at the
start). Add your own there or with the tasks file (next) before a projects file names them. A task
an employee added from a week grid with **Code pending** gets its code in Admin → Tasks → Tasks to
review (Change 21), or from the tasks file.

### 4. Tasks

Only needed for tasks of your own (Change 22, D-230). The `code` column holds the **company's own
task code**, like `DEV`, with the same rules as project codes: capitals and spaces don't matter, two
tasks never share one, a new code must fit `TASK_CODE_FORMAT` (at the start: 2 to 10 letters or
digits). A line finds a task by its code, or by its name when it has no code; a new code adds the
task, or gives the code to the one task of that name that is still Code pending.

<!-- columns: tasks -->
| Column | Needed | Meaning |
|---|---|---|
| `name` | **required** | Up to 80 characters. Without a code, a task with this name is updated and a new name is added with Code pending. |
| `code` | optional | The company's code, like `DEV`. An existing code updates that task; a new one adds the task (or gives the code to the Code pending task of this name). |
| `description` | optional | Up to 500 characters; empty = none. |
| `standard` | optional | true or false: every **new** project starts with the task. Empty = true for a new task, unchanged for one that exists. To put a task on every existing project, use Admin → Tasks to review → **Make available on all projects**. |
| `active` | optional | true or false; empty = true for a new task, unchanged for one that exists. People can book only active tasks. |
<!-- end -->

### 5. Pay

Importing only **adds** pay records. The same line again is skipped; another amount for the same
person and date is a correction (the newer one wins, both stay in the history).

<!-- columns: pay -->
| Column | Needed | Meaning |
|---|---|---|
| `employee_code` | **required** | They must be in the app already. |
| `pay_type` | **required** | SALARIED or HOURLY. |
| `effective_from` | **required** | The first day this pay applies; not before the hire date. Project costs before it stay without a rate. |
| `annual_salary` | optional | In USD. Needed for SALARIED, empty for HOURLY. |
| `hourly_rate` | optional | In USD. Needed for HOURLY; for SALARIED empty = salary ÷ 2,080. |
<!-- end -->

One line per change: for a raise, add a second line for the same person with a later date.

## Step 0: the first HR admin

The import pages need an HR admin, and an empty app has none. Once, from the terminal, with a file
of one line (no role in it: a file never sets one, [D-211](../decisions/D-211-change-18-roles-never-from-a-file.md)):

```
employee_code,email,first_name,last_name,hire_date
E-0001,first.admin@yourcompany.com,First,Admin,2026-01-05
```
```bash
uv run python manage.py import_employees first-admin.csv
uv run python manage.py createsuperuser          # asks for the employee code and a password
```
In Docker:
```bash
docker compose cp first-admin.csv web:/tmp/first-admin.csv
docker compose exec web python manage.py import_employees /tmp/first-admin.csv
docker compose exec web python manage.py createsuperuser
```
While the app has no active HR admin, `createsuperuser` makes this person the first one (audited).
Then log in with that address and give the other HR people their role on their page in
Admin → Employees (for now every HR team member gets the HR admin role, so they can upload).

## Step 6: check the result

Before you invite anyone:

1. **Numbers.** On Data uploads, **Download current data** of each kind and compare it with your
   files.
2. **Upload a download back.** Each preview must say "create 0, update 0" (pay: "add 0") — "The app
   already has exactly this". Anything else means a value didn't arrive as you wrote it.
3. **Managers.** Admin → Employees, filter by manager, for three managers you know: are these their
   people?
4. **Who may see what.** Admin → Employees, filter **Is admin** and **Is payroll**: exactly the people
   you expect? No file sets these: you gave each role on the person's page. This is the most
   important check.
5. **People without a manager** are approved by HR. In the manager filter choose "-": only the head
   of the company should be left.
6. **Pay.** Open two people's Pay page and compare. Reports → Project budget lists anyone with
   hours and no pay under "Rate missing".
7. **Data uploads → Upload history:** one line per file, with your name, the file's name and the
   counts (the audit log has an IMPORT line for each, too).

## If something is wrong

- **A value is wrong:** correct the file and import it again, or change it in the Admin.
- **A person shouldn't be there:** they can't be deleted; deactivate them.
- **Wrong pay:** import or enter the right amount for the same date; it replaces the wrong one.
- **The whole start went wrong, and nobody has used the app yet:** start over with empty databases
  rather than repairing it. Take a backup before step 1 so that you can go back to it
  ([backup and restore](backup-restore.md); on PostgreSQL with `pg_dump`).

No import sends email or makes a login account. People can log in only after step 6.
