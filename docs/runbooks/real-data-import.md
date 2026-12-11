# Loading the company's own data

How to put real teams, employees, projects and pay into the app from files, and how to check the
result ([D-203](../decisions/D-203-change-16-real-data-import.md)). For HR admins and the team that prepares the files.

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
| 1 | Teams (can be skipped, see below) | Admin → Employees → **Import data** |
| 2 | Employees, with team and manager | same |
| 3 | Projects, with budget and allowed tasks | same |
| 4 | Pay | same |
| 5 | Check the result | this page, below |
| 6 | Invitations: people get their login | Admin → Employees → **Invite everyone without an account** |

The order matters: each file builds on the one before.

**Every file works the same way:** choose it → **Check file** → the app shows every problem with its
line, or what it would create and change → **Confirm import**. Until you confirm, nothing is
saved. One problem means nothing of that file is imported. Importing the same file again is
safe: it updates and never adds twice.

## Mapping your export to the columns

Download the template of each file on its page (Excel or CSV, with made-up rows), or take them from
`data/import-templates/`. Then bring your export into that shape:

- **The first line holds the column names.** The order doesn't matter, nor do capitals, spaces and
  hyphens: "Employee Code", "employee-code" and `employee_code` are the same.
- **Extra columns are ignored.** The preview lists them — look there for a misspelled name.
- **A missing optional column changes nothing** for what already exists; new entries get the usual
  start value. The preview lists those, too. **An empty cell** empties the value, unless the
  table says otherwise.
- **Dates** are written like `2026-01-31`. Real date cells in Excel are fine. `01/02/2026` is
  refused, because it can mean two different days.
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

Someone is found by `employee_code`. Nobody is ever deleted: leavers have `status` INACTIVE and an
`end_date`.

<!-- columns: employees -->
| Column | Needed | Meaning |
|---|---|---|
| `employee_code` | **required** | The employee's ID, up to 20 characters. Never change it later. |
| `email` | **required** | The company address (it must end in `COMPANY_EMAIL_DOMAIN`); unique. They log in with it and get their invitation there. |
| `first_name` | **required** | |
| `last_name` | **required** | |
| `job_title` | **required** | |
| `team` | optional | The team's name, spelled the same everywhere; empty = no team. |
| `department` | optional | The team's department. Needed only for a team the app doesn't have yet. |
| `manager_code` | optional | The manager's `employee_code`, in this file (before or after) or in the app; empty = no manager: HR then approves their time. |
| `location` | optional | |
| `hire_date` | optional | Weeks before it aren't expected, and pay can't start before it. |
| `end_date` | optional | The last working day; empty = none. |
| `expected_weekly_hours` | optional | 0.25 to 80 in quarter hours, e.g. 37.5; empty = 40 for someone new, unchanged for someone who exists. |
| `status` | optional | ACTIVE or INACTIVE; empty = ACTIVE. |
| `is_admin` | optional | true for an HR admin, who sees and changes everything, **pay included**. |
| `is_payroll` | optional | true for payroll staff. |
<!-- end -->

The app refuses: an unknown manager, a manager who is inactive, a loop (A manages B manages A), an ID
or address twice, an address of another domain, and a file that would leave no active HR admin or
take your own admin right away.

### 3. Projects

The app gives every project its own code (I-001, I-002 …). If people need the company's number,
put it into the name: "P-4711 Customer Portal". It then shows and can be searched everywhere.

<!-- columns: projects -->
| Column | Needed | Meaning |
|---|---|---|
| `name` | **required** | Up to 120 characters. Without a code, a project with this name is updated and a new name is added. |
| `code` | optional | The app's code of a project that exists, e.g. to rename it. Empty for a new project. |
| `active` | optional | true or false; empty = true. People can book time only on active projects. |
| `budget` | optional | In USD, like 25000; empty = no budget. |
| `costs_from` | optional | Costs count from this date; empty = all time. |
| `allowed_tasks` | optional | Task codes like `DEV;TST`. Empty = every active task for a new project, unchanged for one that exists. |
<!-- end -->

The task codes are in Admin → Projects → Tasks (PLN, DES, DEV, TST, REL, SUP, SEC, DOC, MTG at the
start). Add your own there first: tasks are not imported.

### 4. Pay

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

The import pages need an admin, and an empty app has none. Once, from the Terminal, with a file of
one line:

```
employee_code,email,first_name,last_name,job_title,is_admin
E-0001,first.admin@yourcompany.com,First,Admin,HR Manager,true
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
Then log in with that address. Leave this person in the employees file, with `is_admin` true.

## Step 5: check the result

Before you invite anyone:

1. **Numbers.** Import data shows how many teams, employees, projects and employees with pay the app
   now has. Compare them with your files.
2. **Import the same files once more.** Each preview must say "create 0, update 0" (pay: "add 0").
   Cancel it. Anything else means a value didn't arrive as you wrote it.
3. **Managers.** Admin → Employees, filter by manager, for three managers you know: are these their
   people?
4. **Who may see what.** Admin → Employees, filter **Is admin** and **Is payroll**: exactly the people
   you expect? This is the most important check.
5. **People without a manager** are approved by HR. In the manager filter choose "-": only the head
   of the company should be left.
6. **Pay.** Open two people's Pay page and compare. Reports → Project budget lists anyone with
   hours and no pay under "Rate missing".
7. **Admin → Audit → Audit logs**, filter action IMPORT: one line per file, with your name, the file's
   name and the counts.

## If something is wrong

- **A value is wrong:** correct the file and import it again, or change it in the Admin.
- **A person shouldn't be there:** they can't be deleted; deactivate them.
- **Wrong pay:** import or enter the right amount for the same date; it replaces the wrong one.
- **The whole start went wrong, and nobody has used the app yet:** start over with empty databases
  rather than repairing it. Take a backup before step 1 so that you can go back to it
  ([backup and restore](backup-restore.md); on PostgreSQL with `pg_dump`).

No import sends email or makes a login account. People can log in only after step 6.
