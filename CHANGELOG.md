# Changelog

Every phase and change of the Employee Timesheet App, newest first, with its commit. Decisions
(D-xx) are in [docs/decisions/](docs/decisions/README.md) and tests (T-xx) in
[docs/testing.md](docs/testing.md). The original phase prompts are in the historical
[build guide](docs/BUILD_GUIDE.md).

| Version | Change | Commit | Date |
|---|---|---|---|
| 5.9 | [Change 22 – Keep the system up to date by uploading files](#59--change-22--keep-the-system-up-to-date-by-uploading-files) | commit pending | 2026-12-15 |
| 5.8 | [Change 21 – Employees add a missing task](#58--change-21--employees-add-a-missing-task) | `199aaee` | 2026-12-15 |
| 5.7 | [Fix – Backup and restore with only docker.env](#57--fix--backup-and-restore-with-only-dockerenv) | `acdf395` | 2026-12-14 |
| 5.6 | [Change 20 – The company's project codes; add a missing project](#56--change-20--the-companys-project-codes-add-a-missing-project) | `af58f6a` | 2026-12-14 |
| 5.5 | [Change 19 – Employees create their own login](#55--change-19--employees-create-their-own-login) | `9cb59ab` | 2026-12-14 |
| 5.4 | [Change 18 – The company's employee file as it is](#54--change-18--the-companys-employee-file-as-it-is) | `83bbf5d` | 2026-12-14 |
| 5.3 | [Change 17 – PostgreSQL only, secured as in a company](#53--change-17--postgresql-only-secured-as-in-a-company) | `561facf` | 2026-12-14 |
| 5.2 | [Change 16 – Ready for real data, Part C: imports and guards](#52--change-16--ready-for-real-data-part-c-imports-and-guards) | `5274f9e` | 2026-12-10 |
| 5.1 | [Change 16 – Ready for real data, Part B: who viewed pay](#51--change-16--ready-for-real-data-part-b-who-viewed-pay) | `388d9ef` | 2026-12-10 |
| 5.0 | [Change 16 – Ready for real data, Part A: login safety](#50--change-16--ready-for-real-data-part-a-login-safety) | `50cbb00` | 2026-12-10 |
| 4.11 | [Refactor R4c – First day and docs (Part B)](#411--refactor-r4c--first-day-and-docs-part-b) | `449163c` | 2026-12-10 |
| 4.10 | [Refactor R4c – Pre-handover fixes (Part A)](#410--refactor-r4c--pre-handover-fixes-part-a) | `745b34e` | 2026-12-10 |
| 4.9 | [Refactor R4b – Docker, any OS, handover (Part B)](#49--refactor-r4b--docker-any-os-handover-part-b) | `58557d8` | 2026-12-09 |
| 4.8 | [Refactor R4b – PostgreSQL support (Part A)](#48--refactor-r4b--postgresql-support-part-a) | `e3d3884` | 2026-12-09 |
| 4.7 | [Refactor R4a – Package updates, pre-commit checks, GitHub Actions CI](#47--refactor-r4a--package-updates-pre-commit-checks-github-actions-ci) | `68d2cef` | 2026-12-08 |
| 4.6 | [Change 15 (UI-2) – Smooth interactions, Part B](#46--change-15-ui-2--smooth-interactions-part-b) | `2f94439` | 2026-12-08 |
| 4.5 | [Change 15 (UI-2) – Smooth interactions, Part A](#45--change-15-ui-2--smooth-interactions-part-a) | `5435b29` | 2026-12-08 |
| 4.4 | [Change 14 (UI-1) – New visual design, Part B](#44--change-14-ui-1--new-visual-design-part-b) | `0b311e9` | 2026-12-07 |
| 4.3 | [Change 14 (UI-1) – New visual design, Part A](#43--change-14-ui-1--new-visual-design-part-a) | `4bb6c6f` | 2026-12-07 |
| 4.2 | [Change 13 – Email notifications](#42--change-13--email-notifications) | `d4cb9ab` | 2026-11-03 |
| 4.1 | [Refactor R3 – Documentation](#41--refactor-r3--documentation) | `4a9c7b7` | 2026-10-30 |
| 4.0 | [Refactor R2 – Own apps; everything in apps/](#40--refactor-r2--own-apps-everything-in-apps) | `6421d8e` | 2026-10-30 |
| 3.9 | [Refactor R1 – Code layout](#39--refactor-r1--code-layout) | `228eae6` | 2026-10-30 |
| 3.8 | [Change 12 – Employee pay, project budgets and labour cost](#38--change-12--employee-pay-project-budgets-and-labour-cost) | `062a78f` | 2026-10-28 |
| 3.7 | [Change 11b – Only the report filters that make a difference](#37--change-11b--only-the-report-filters-that-make-a-difference) | `4dd8155` | 2026-10-28 |
| 3.6 | [Change 11 – Reports → Project hours](#36--change-11--reports--project-hours) | `23fcc6b` | 2026-10-28 |
| 3.5 | [Change 10b – Project I-codes and project search](#35--change-10b--project-i-codes-and-project-search) | `8c00c54` | 2026-10-28 |
| 3.4 | [Change 10 – Project tasks and charge codes](#34--change-10--project-tasks-and-charge-codes) | `22466dc` | 2026-10-28 |
| 3.3 | [README and first-run checks](#33--readme-and-first-run-checks) | `e17cc7d` | 2026-10-28 |
| 3.2 | [Change 9 – Managers decide everyone](#32--change-9--managers-decide-everyone) | `0f34b45` | 2026-10-26 |
| 3.1 | [Change 8 – Pay period register](#31--change-8--pay-period-register) | `85f22e2` | 2026-10-26 |
| 3.0 / 2.9 | [Changes 6 and 7 – Optional reason; edit or delete a whole row](#30--29--changes-6-and-7--optional-reason-edit-or-delete-a-whole-row) | `23439ce` | 2026-10-26 |
| 2.8 | [Change 5 – Easier multiple time slots](#28--change-5--easier-multiple-time-slots) | `40e2f07` | 2026-10-25 |
| 2.7 | [Change 4 – Automatic pay adjustments](#27--change-4--automatic-pay-adjustments) | `fc2606b` | 2026-10-25 |
| 2.6 / 2.5 | [Changes 2 and 3 – Weekly grid; Sunday-to-Saturday week](#26--25--changes-2-and-3--weekly-grid-sunday-to-saturday-week) | `39485cd` | 2026-10-25 |
| 2.4 | [Change 1 – Modern UI](#24--change-1--modern-ui) | `7f19f32` | 2026-10-24 |
| 2.3 | [Version 1 – Phases 0–12](#23--version-1--phases-012) | `9a54543` … `bad0b31` | 2026-10-22 – 2026-10-24 |
| 2.2 | [Decisions log](#22--decisions-log) | `93226f6` | 2026-10-22 |
| 2.0 – 2.1 | [Starter kit](#20--21--starter-kit) | `f734ae0` | 2026-10-21 |

## 5.9 – Change 22 – Keep the system up to date by uploading files

HR keeps people, teams, projects, tasks and pay current by uploading Excel or CSV files — no
developer needed ([D-228](docs/decisions/D-228-change-22-data-uploads-page.md) – [D-234](docs/decisions/D-234-change-22-the-guide-for-hr.md), T-481 … T-490). Changes D-203, D-210, D-221 and D-227.
- **Admin → Data uploads:** one page with a card per kind — Teams, People, Projects, Tasks, Pay —
  showing the last upload (when, by whom, the result), the saved column matching, **Upload**,
  **Download current data** and an empty template. Linked in the Admin header and from the
  Employees list. The old import pages moved here; their addresses still work.
- **Column matching for every kind** (as Change 18 did for people): saved per kind, offered next
  time, editable. A file whose every column is known goes straight to the check (the owner's
  choice; the people file too); **Change column matching** opens the page. Dates in the projects
  and pay files may now be written like 31/01/2026 (asked when unclear).
- **The tasks file:** code (or Code pending), name, description, standard, active — the rules of
  the projects file and Change 21, shared in one place.
- **Download current data:** each kind as Excel in exactly the upload's columns; uploaded back
  unchanged it changes nothing. The pay download needs pay access and is recorded in Pay views.
- **Upload history:** every upload — imported, refused or only checked — with who, when, the file,
  rows added, updated, ended and refused; the file is kept 30 days (`UPLOAD_FILES_KEEP_DAYS`; a pay
  file in the payroll database), then removed and audited.
- **Warnings before confirming:** more than 10 % of the people ending
  (`UPLOAD_WARNING_PERCENT`), a manager left with nobody, a project or task with hours closed, many
  codes changing — HR ticks "I have checked this" (checked by the service too). No pay warning
  (the owner's choice).
- **A guide for HR** with screenshots, `docs/runbooks/maintaining-data.md`, also shown in the
  Admin (How to keep the data up to date).
- **Migrations:** `directory 0009` (the upload history), `compensation 0003` (kept pay files, in
  the payroll database), `audit 0007` (two Pay views kinds, choices only). New tables only.
- **Tests:** 574 (511 + 63 browser, none skipped), coverage 98.74 % (it was 98.68 %); every new rule
  passed the "remove one rule" check (29 of 29 caught); every kind's download uploaded back changes
  nothing on the demo company; screenshots checked in light and dark, desktop and phone.

## 5.8 – Change 21 – Employees add a missing task

Tasks work like projects (Change 20): an employee can add a task that is missing while entering a
timesheet, and task codes are the company's ([D-223](docs/decisions/D-223-change-21-the-companys-task-codes.md) – [D-227](docs/decisions/D-227-change-21-projects-file-and-task-codes.md), T-467 … T-480).
Changes D-148, D-149, D-150, D-152, D-153, D-203, D-218, D-220 and D-221.
- **The Task picker is a search box** in every week grid (own week, Edit directly, Approvals
  edit) — the Project box's component, one script for both (`projects/search_box.js`). It lists
  the project's tasks by code or name, then "Not in the list?": **Use <task> on this project** (an
  existing task the project doesn't list: allowed there at once, audited, HR told — the owner's
  choice), **Add task with code X** (a valid code nobody has) and **Other – task not in the list**
  (Code pending), with a name and an optional description. Tasks with the same code or a similar
  name are offered first. A new task is allowed **on that project only** (colleagues on it see it),
  is not standard, records who added it, when and where; audited; HR admins get "New task to
  review" (`NOTIFY_HR_OF_NEW_TASKS`, on). A per-person daily limit can be switched on
  (`TASK_ADDS_PER_DAY`, off). The shared rules of adding (similar names, the limit, the checks)
  live once in `apps/projects/services/adding.py`.
- **Task codes:** the company's, like project codes — one service (`codes.TASKS`): capitals and
  spaces don't count, unique, the format setting `TASK_CODE_PATTERN` / `TASK_CODE_FORMAT` (at the
  start 2 to 10 letters or digits), empty = **Code pending**. HR may now set, correct or clear a
  task's code in Admin (it was fixed). The nine codes are kept.
- **Standard tasks:** a new project starts with the **standard** tasks (it was every active task):
  Admin, a projects file, a project an employee adds. The nine tasks are standard.
- **Tasks to review** (Admin → Projects → Tasks): added and not reviewed, or Code pending; who,
  when, on which project, where allowed, hours, people. Set the code, rename, close, Mark
  reviewed, **Make available on all projects** (every active project and the standard list — the
  owner's choice), or **Merge into…** another task: its entries move there and nothing else changes
  (hours, approvals, pay, payroll registers); every project that allowed the duplicate also allows
  the target; the duplicate is closed, leaves the projects' lists and its code is freed. A week
  still open with the old task saves to the new one.
- **Tasks known by their id:** the grid's rows, the posted form, reports, costs and dashboards
  group by the task's id, so two Code pending tasks never mix; "Code pending" for such tasks in
  the grid, charge codes, reports, Excel/CSV, costs, dashboards, emails and audit rows. A page drawn
  before the update still saves. Messages about a Code pending row name its project and task.
- **Projects file:** `allowed_tasks` codes are normalized; Code pending tasks stay allowed; a new
  project without the column gets the standard tasks.
- **Demo:** one task an employee added ("Data migration", Code pending) waiting for review.
- **Migrations:** `projects 0003` (codes kept and written in capitals, code may be empty, new
  fields; can be undone while every task has a code), `notifications 0005` (a choice only).
- **Tests:** 564 (503 + 61 browser, none skipped), coverage 98.68 %; every new rule passed the
  "remove one rule" check (26 of 26 caught); screenshots checked in light and dark, desktop and
  phone.

## 5.7 – Fix – Backup and restore with only docker.env

Found while rehearsing a hand-over on a fresh copy (`git archive`: no `.env`, only `docker.env`):
`python tasks.py restore …` stopped with "Set the DJANGO_SECRET_KEY environment variable" before
changing anything ([D-222](docs/decisions/D-222-backup-and-restore-on-a-docker-only-copy.md), T-465, T-466).
- On a copy with **only `docker.env`**, `python tasks.py backup` / `restore` (and `make backup` /
  `make restore`) now run in a one-off container of the app image (`docker compose run --rm
  web …`), which reads `docker.env` itself: nothing is read or shown on the computer. The
  backups folder is shared, so backups still land in `backups/postgres/`; `--dir` and a backup
  folder elsewhere are shared too. macOS, Linux and Windows alike.
- The app image now has PostgreSQL 18's tools (they were only in the test image).
- With a `.env` (your own set-up) nothing changes.
- **Tests:** T-465 (the commands on a Docker-only copy, no setting shown), T-466 (a real backup
  and restore from a copy with no `.env`); T-429 adjusted. 550 tests (492 + 58 browser), coverage
  98.73 %. Rehearsed for real on a fresh copy with only `docker.env`.

## 5.6 – Change 20 – The company's project codes; add a missing project

Projects carry the company's own codes, and an employee can add a project that is missing while
entering a timesheet ([D-217](docs/decisions/D-217-change-20-the-companys-project-codes.md) – [D-221](docs/decisions/D-221-change-20-project-import-takes-the-companys-codes.md), T-452 … T-464). Replaces D-155 and D-159.
- **The company's codes:** the app no longer numbers projects (I-001, I-002 …). HR types the code in
  Admin → Projects and may correct it; capitals and spaces don't count (i-4711 = I-4711); codes are
  unique; a new code must fit the format setting (`PROJECT_CODE_PATTERN` / `PROJECT_CODE_FORMAT`;
  at the start I, then letters, digits or dashes, at most 20). Existing codes are kept. Lists sort
  by code, Code pending last.
- **Add a missing project** in every week grid's search box: "Add project with code X" (a valid
  code nobody has) or "Other – project not in the list" (Code pending), with a name and an optional
  description. Projects with the same code or a similar name are offered first. The new project is
  usable by everyone at once, with every active task, no budget; audited; HR admins get "New
  project to review" (`NOTIFY_HR_OF_NEW_PROJECTS`, on). A per-person daily limit can be switched
  on (`PROJECT_ADDS_PER_DAY`, off).
- **Projects to review** (Admin → Projects): added and not reviewed, or Code pending; who, when,
  hours, people. Set the code, rename, close, Mark reviewed, or **Merge into…** another project: its
  entries move there and nothing else changes (hours, approvals, pay, payroll registers); the
  target also allows their tasks; the duplicate is closed and its code freed. A week still open
  with the old project saves to the new one.
- **"Code pending"** everywhere a code is shown — grid, charge codes, reports, Excel/CSV, costs,
  dashboards, palette, emails — never a made-up code; report and palette links now use the
  project's id (old links with a code still work).
- **Projects file:** the code column is the company's code as given; a new code adds the project
  (or gives the code to the Code pending project of that name); no code adds a Code pending one.
- **Demo:** made-up company codes, not in order (I-4711 Customer Portal, I-0457 Mobile App …), and
  one project an employee added (Warehouse Audit, Code pending) waiting for review.
- **Migrations:** `projects 0002` (codes kept, numbers dropped, new fields; can be undone),
  `notifications 0004` (a choice only, no SQL).
- **Tests:** 548 (490 + 58 browser, none skipped), coverage 98.73 %; every new rule passed the
  "remove one rule" check (39 of 39 caught).

## 5.5 – Change 19 – Employees create their own login

No company SSO: an employee whose company email is in the app creates their own login, proving the
address is theirs with a link sent to it ([D-215](docs/decisions/D-215-change-19-create-your-own-login.md), [D-216](docs/decisions/D-216-change-19-hr-hears-of-logins-with-a-role.md), T-445 … T-451).
- **Create your login** on the login page: type the company email; the page answers the same
  whatever was typed, in about the same time. An active employee without a login gets a one-time
  link (1 hour, used once, only its hash stored) to choose a password and is logged in; one who
  has a login gets an email saying so, pointing to "Forgot your password?"; nobody else gets
  anything.
- **One request count** with "Forgot your password?" (3 an hour per address, 10 per network
  address). Every request, link, use and expiry is audited; an address of nobody only as a
  fingerprint. Without email the page says it is unavailable and to contact HR.
- **HR invitations stay**, with the same link code and password page.
- **A new login with the HR admin or payroll role** emails every other HR admin (no pay).
- **Migrations:** `directory 0008`, `notifications 0003` (choices only, no SQL).
- **GitHub fixed:** the runs for Changes 17 and 18 stopped at their first step: the workflow's
  database step, rewritten in Change 17, broke a style rule of the workflow checker (shellcheck
  SC2129), so their tests never ran on GitHub. The step now writes its four lines at once; the
  pre-commit checks and the history scan pass. T-374 no longer asks a real database whether it
  is migrated (it waited two minutes where it isn't, as on GitHub).
- **Tests:** 535 (480 + 55 browser, none skipped), coverage 98.82 %; every new rule passed
  the "remove one rule" check (18 of 18 caught).

## 5.4 – Change 18 – The company's employee file as it is

HR uploads the company's own employee file without editing it ([D-210](docs/decisions/D-210-change-18-the-company-file-as-it-is.md) – [D-214](docs/decisions/D-214-change-18-tasks-wait-for-the-start-up.md), T-430 … T-444).
- **Column matching:** after the upload HR says which column holds what (full name or first + last
  name, user ID, email, start date, and optional manager, team, department, job title, end date,
  status, location, weekly hours); proposed from the usual names and the last import, saved with
  the import (audited) and editable. Full names are split; Excel and the usual date formats are
  read, and the page asks once when a date like 03/04/2026 could mean two days. Start date is now
  required, job title optional. A made-up example with other column names, as CSV and Excel.
- **Roles never from a file:** HR admin and payroll are set only on the employee's page; the first
  HR admin by `createsuperuser` while the app has none. Who may import is one rule,
  `permissions.can_import`, ready for a finer HR role later.
- **Leavers:** a passed end date or a leaver status ends employment with Admin → Deactivate's
  checks; a future end date keeps the person active until then; people in the app but not in the
  file are listed, never changed.
- **Hours after the last working day** are kept, marked, read-only and count nowhere — totals,
  approvals, payroll, reports, analytics; listed for HR (Admin → Employees → Hours after last
  working day) and audited; if they were approved or paid, payroll gets an adjustment in the next
  register, never an edit of an old one; they count again if the end date moves. Deactivate now
  accepts an end date before the last hours.
- **Small fix:** `tasks.py demo` and the reminder tasks wait while the web container is still
  starting, or say so in one line, instead of a traceback.
- **Migration:** `directory 0007` (the saved column matching; job title may be empty).
- **Tests:** 528 (474 + 54 browser, none skipped), coverage 98.80 %; T-430 … T-444.

## 5.3 – Change 17 – PostgreSQL only, secured as in a company

One database type, set up the way a company secures it ([D-206](docs/decisions/D-206-change-17-postgresql-only.md) – [D-209](docs/decisions/D-209-change-17-backup-and-restore-of-both-databases.md), T-420 … T-429).
Pages, permissions, numbers, downloads and emails are unchanged.
- **PostgreSQL only:** no SQLite anywhere in the app, settings, tasks, tests or GitHub workflow.
  With no database address, the Docker database on 127.0.0.1:5433; `make run`, `make test`,
  `make test-fast`, `make e2e`, `make migrate`, `make demo`, `make backup`, `make restore` and their
  `tasks.py` twins start it by themselves (`make run` also migrates). The README has one quick
  start (Docker); the setup runbook is about working on the code.
- **All pay in the payroll database:** salaries, rates and pay history moved behind the payroll
  logins; no link across the databases (people by number). A pay change and its audit row are
  written together or not at all. The audit rows of pay changes hold the pay record numbers, no
  amounts; Admin → Audit log shows the amounts as before.
- **An owner and an app login for each database:** the owner builds tables (migrations,
  backups), the app runs with a login that can only work with rows, and may only read and add in
  the audit log, the pay-views log and pay history — PostgreSQL refuses a change or deletion
  there. Set after every migrate (`db_logins.py`); `migrate` refuses the app login. The unit and
  integration tests run with the app login's rights. The audit time is now written with the row
  instead of being corrected afterwards (no row changes).
- **Backup and restore of both databases together:** `make backup` → `backups/postgres/<date-time>/`
  (pg_dump, checksums, private to your user; they hold pay); `make restore BACKUP=<folder>`
  refuses one database without the other or a changed file, takes a safety backup, replaces each
  database in one transaction and puts both back if either fails. A test rehearses a full restore.
  `backup_db` (SQLite) is gone.
- **Migrations:** `audit 0006` (no SQL), `directory 0006` (removes the old pay table from the main
  database; refuses while it holds pay), `compensation 0002` (the pay table in the payroll
  database). Docker: new `docker.env` database lines (four logins), then start over.
- Your old SQLite files and backups were not touched; see [backup and restore](docs/runbooks/backup-restore.md#the-old-sqlite-files).
- **Tests:** 513 (461 + 52 browser, none skipped), coverage 98.80 %; T-113 and T-351 retired.

## 5.2 – Change 16 – Ready for real data, Part C: imports and guards

The company's own data can be loaded from files, and can't be mixed with the demo company
([D-203](docs/decisions/D-203-change-16-real-data-import.md), [D-204](docs/decisions/D-204-change-16-no-demo-company-next-to-real-data.md), [D-205](docs/decisions/D-205-change-16-a-login-for-each-database.md), T-407 … T-419). No migration.
- **Admin → Employees → Import data:** teams, employees, projects (with budget and allowed tasks)
  and pay, from CSV or Excel, in that order. Upload, check, confirm: every problem with its line,
  a preview that changes nothing, all or nothing per file, safe to repeat, audited. No email,
  no login accounts. "Import CSV" and "Import pay CSV" are replaced by this page.
- **Columns by their names, in any order;** unknown ones are ignored and named. Only what can't be
  left out is required (employees: ID, email, names, job title; before: 13 columns); a missing
  optional column changes nothing. New: `expected_weekly_hours`.
- **Templates with made-up rows** and the runbook `docs/runbooks/real-data-import.md`.
- **Demo guard:** `seed_demo` refuses when either database holds anything, and always with
  production settings.
- **A login for each PostgreSQL database** in Docker and GitHub's tests; the app warns when one
  user opens both, production settings refuse. Salaries stay in the main database, and the docs
  say so.
- **Files with real data can't be committed:** CSV and Excel files outside `data/` are ignored by
  Git and refused by the commit check.
- The Cancel button of the Admin's own pages is readable again in both themes.
- **Tests:** 505 (452 + 52 browser on each database, 1 skipped on each).
- **Afterwards, tests only (no change in the app):** T-394 failed once at random on GitHub, for
  Part B's commit. After a login the test read the page before its scripts had run. Every login
  in a browser test now goes through one step that waits for the new page to be ready (T-357
  checks it). Four more tests that depended on a quick machine no longer do: T-167, T-324, T-334
  and T-336 ([D-191](docs/decisions/D-191-refactor-r4c-browser-tests-wait-until-a-page-is-ready.md)).
- **Afterwards, docs only:** "Before you start" in the README and the handover: what a computer needs
  before the first Docker command, with a check for each point and measured sizes and versions.

## 5.1 – Change 16 – Ready for real data, Part B: who viewed pay

Looking at pay now leaves a trace ([D-202](docs/decisions/D-202-change-16-who-viewed-pay.md), T-401 … T-406). **Migration:**
`audit/0005_pay_views` (one new table, one new audit action for Part C). Nothing stored is changed.
- **One line per page opened or file downloaded** that shows a salary, a rate, a cost or payroll
  hours: the employee, Pay and pay-change audit pages in the Admin, the Pay CSV export and import
  preview, Project budget (page, Excel, CSV), payroll registers and all payroll CSVs, and the
  Admin's payroll week records. It says who, when, what and whose — never an amount.
- **No trace, no view:** if the line can't be written, the page or file isn't shown.
- **Admin → Audit → Pay views** for HR admins only: filters by person, what and date, search by
  employee; nobody can change or delete a line.
- Nothing else changed: the same people see the same pages, numbers and files.
- **Tests:** 491 (439 + 51 browser on each database, 1 skipped on each).

## 5.0 – Change 16 – Ready for real data, Part A: login safety

Nobody can take an account by knowing an email address, logins end by themselves, and wrong
passwords lock the place they come from, not a colleague ([D-197](docs/decisions/D-197-change-16-one-time-links-by-email.md) …
[D-201](docs/decisions/D-201-change-16-lockout-by-place-and-known-browsers.md), T-375 … T-400).
**Migrations:** `directory/0005_account_links` (two new tables), `notifications/0002_link_kinds`
(no table change). Nothing stored is changed.
- **Sign-up by invitation only.** HR admins invite one person, several, or everyone without an
  account; the email holds a link that works once, for 7 days. Admin → Invitations shows
  pending, used, expired and revoked ones, with Send again and Revoke. The open sign-up is gone;
  existing accounts are untouched.
- **Forgot your password?** A link by email, good once, for an hour; the same answer for every
  address; limits per address and per network address; a new password ends that person's other
  logins. HR's own reset stays.
- **A login ends** after 30 minutes without activity and after 12 hours (before: 14 days). A
  warning comes two minutes before, also in the Admin; the open week saves itself; hours that
  can't be saved are offered back after logging in again.
- **Lockout:** 5 wrong passwords lock an account where they were typed; 50 from one network
  address lock that address; a browser that logged in before is judged by its own mistakes only.
  HR can clear a lockout (audited). `TRUSTED_PROXY_COUNT` must be set behind a proxy.
- The package's "Clean up expired attempts" in the Admin, which deleted without an audit row, is
  gone. One-time links never appear in a log.
- **New settings** (safe defaults): `INVITATION_DAYS`, `PASSWORD_RESET_MINUTES`,
  `SESSION_IDLE_MINUTES`, `SESSION_MAX_HOURS`, `LOCKOUT_ADDRESS_LIMIT`, `LOCKOUT_ACCOUNT_LIMIT`,
  `TRUSTED_PROXY_COUNT`.
- **Tests:** 485 (434 + 50 browser on each database, 1 skipped on each).

## 4.11 – Refactor R4c – First day and docs (Part B)

The remaining findings of the readiness review ([D-196](docs/decisions/D-196-refactor-r4c-first-day-in-docker.md), T-374). No migration; no
change to pages, numbers, permissions, downloads or emails.
- **Tasks in the web container:** `lint`, `test`, `test-fast` and `e2e` stop with one line
  naming `docker compose run --rm tests python tasks.py <task>` where the test tools are not
  installed; the image is as small as before. README, handover, Docker runbook and
  CONTRIBUTING say so.
- **An unedited `docker.env`:** the first line of `docker compose logs web` names the example
  value that was not changed; README quick start A checks with `docker compose ps`.
- **One address:** email links and docs use `http://127.0.0.1:8000` (inbox `:8025`).
- **Stale docs corrected:** the first-run messages name `docker.env` too and point to the
  demo-data runbook; the example tests in `docs/testing.md` are real tests; test counts;
  handover (`CSRF_TRUSTED_ORIGINS`, the mail rule, the error log); architecture (managers
  approve direct reports only, Docker files, settings and scripts lists); SQLite-only wording
  in requirements, the payroll guide and the payroll runbook; the reminder example date;
  the image digests of uv and Mailpit in the updating runbook.
- **Handover:** new sections "Tell the team on day one" (7 points) and "Before real data"
  (the review's 13 points).
- **Tests:** 457 (410 + 46 browser on each database, 1 skipped on each).

## 4.10 – Refactor R4c – Pre-handover fixes (Part A)

Six findings of the final readiness review of `19fe1e5`, fixed
([D-191](docs/decisions/D-191-refactor-r4c-browser-tests-wait-until-a-page-is-ready.md) …
[D-195](docs/decisions/D-195-refactor-r4c-server-errors-are-logged-without-data.md), T-357 … T-373). No migration.
Nothing about permissions, numbers, pages, downloads or emails changed.
- **Browser tests no longer fail at random.** Cause, proven with slowed downloads: a test
  clicked before the page's scripts had arrived (a sidebar link was then an ordinary link, a
  grid cell opened nothing), or clicked on the page that was leaving. `js/app.js` now marks a
  ready page (`data-ts-ready`, invisible), and the test browser cannot click before that —
  for every test at once, without sleeps. Proof: with slowed downloads T-323 and T-149 failed
  every time before and the whole browser suite passes after; 5 full browser runs in Docker
  on PostgreSQL and 3 on SQLite, all green.
- **Browsers keep no copy of a logged-in page:** `Cache-Control: no-store` on every answer to
  a logged-in person (pages, downloads, pieces of a page); static files unchanged. After the
  login has ended on the server, Back shows the login page, not a saved Project budget.
- **Payroll acts only on a real pay period:** Finalize & export refuses a date that is not
  the first day of a pay period, a period that has not ended, and one before the first period
  the app has data for; such a period has no page. Mark as paid without a register answers
  with a message. `docs/runbooks/payroll-run.md` has a read-only command that lists a
  register saved for such a date before this change.
- **A week always starts on Sunday:** unlock, save, autosave and change request refuse any
  other date in the service; Unlock on Approvals also refuses a week outside its period.
- **Tests for the rules that had none:** login needed for every address (walks the URL list),
  CSRF, the security headers, the team week page, own approver, time entries in the Admin,
  the "manages nobody" report, the import's 1 MB limit, an expired pay import preview.
  Checked by removing each rule in a scratch copy: every one is now noticed by a test.
- **Errors are logged:** a server error goes to the console with its traceback, DEBUG on or
  off — never the form that was sent, nor the text of a database error.
- **Tests:** 456 (409 + 46 browser on each database, 1 skipped on each); coverage 98.59 % on
  SQLite and 98.56 % on PostgreSQL (before: 98.49 % / 98.47 %).

## 4.9 – Refactor R4b – Docker, any OS, handover (Part B)

The project can be started, seeded and tested with only Git and Docker on Windows, macOS or
Linux, and is documented for a team taking it over
([D-189](docs/decisions/D-189-refactor-r4b-docker-for-local-development.md),
[D-190](docs/decisions/D-190-refactor-r4b-any-os-task-runner.md), T-352 … T-356). No migration.
- **Docker** (local development only): `Dockerfile` (python:3.13-slim, locked packages with
  uv, ordinary user, pinned base images; targets `app` and `test`), `compose.yaml` (web, db =
  PostgreSQL 18 in "C" order with a health check and the volume `timesheet_pgdata`, mailpit,
  and `tests` on request), `docker.env.example` (copied to the private `docker.env`),
  `.dockerignore`, `scripts/check_image.py`. Start `docker compose up -d --build`; demo
  `docker compose exec web python tasks.py demo`; tests `docker compose run --rm tests`; stop
  `docker compose down`; reset `docker compose down --volumes`.
- **Email in Docker goes only to Mailpit**, which shares the app container's network: the app
  sends to `localhost`, so the mail rule of D-175 is unchanged.
- **Any operating system:** `tasks.py` gives every `make` task a twin that needs no make and
  no shell; `.gitattributes` fixes line endings; the Friday reminder is documented as one
  command for cron, Windows Task Scheduler or a cloud scheduler (launchd stays as an optional
  Mac example; no scheduler is added).
- **GitHub Actions:** the tests run on SQLite and on PostgreSQL side by side, and a new job
  builds the Docker images; still no secrets, nothing uploaded or pushed.
- **Docs:** README with three quick starts; new `docs/handover.md` (what the app does, start,
  test, where the rules live, what the tests cover, and "NOT DONE — your decision") and
  `docs/runbooks/docker.md`.
- **One small fix in the app** (asked for with this change): the command palette, opened again,
  no longer shows the previous search's results for an instant (T-352).
- **Tests:** 439 (393 + 45 browser on each database, 1 skipped on each); coverage 98.49 % on
  SQLite and 98.47 % on PostgreSQL, unchanged. The PostgreSQL run was made inside Docker.
- Nothing else about pages, numbers, permissions, URLs, downloads or emails changed; SQLite
  and `make run` work as before.

## 4.8 – Refactor R4b – PostgreSQL support (Part A)

The app runs on PostgreSQL as well as SQLite, with no change in how it looks or behaves
([D-188](docs/decisions/D-188-refactor-r4b-postgresql-support.md), T-342 … T-351). Part B (Docker,
any OS, GitHub on PostgreSQL, handover docs) follows.
- **One migration:** `audit/0004_widen_entity_id` (the audit log's entity id: 40 → 254
  characters; nothing stored changes). After updating: back up, then `make migrate`.
- **Which database:** the two SQLite files unless `DATABASE_URL` and `PAYROLL_DATABASE_URL` are
  both set (`config/settings/databases.py`); only one, or the same database twice, is refused.
  New package: `psycopg[binary]` 3.3.10 (the PostgreSQL driver; unused on SQLite).
- **What differed on PostgreSQL, fixed for both databases:** the audit column that was too
  narrow for emails and team names; the CSV import now reports over-long values as line errors;
  rows without a start time are ordered first on purpose (`TimeEntry.BY_START_TIME`); name
  orderings end with a unique key; one lock order for save / submit / edit / approve / reject
  (`approvals.lock_person`); one payroll writer at a time (`payroll/services/locks.py`); a NUL
  character in a request is refused with 400; PostgreSQL databases are created in "C" sort
  order (warning `directory.W002` otherwise); `backup_db` says it is SQLite-only on PostgreSQL.
- **A flaky browser test fixed at the root** (T-243, "database table is locked"): the test
  waited for "Draft saved." after a second save, and the first save's message was still on the
  page, so it read the database while the save was running. Every browser test now takes old
  messages away before the click whose message it waits for (`helpers.forget_toasts`, T-342),
  and browser tests on SQLite use throwaway database files instead of Django's shared
  in-memory databases (T-343). The palette test (T-336) had the same kind of slip — it could
  click the previous search's result, still shown for an instant after reopening — and now
  waits for its own result. Proof: that test 50 times and the whole browser suite 10 times on
  SQLite, and the suite 6 times on PostgreSQL, without a failure.
- **Tests on PostgreSQL:** `tests/conftest.py` keeps PostgreSQL's background housekeeping off
  the *test* databases' tables (it could record "empty table" in the middle of a test and make
  one query take minutes); the Team page's "Reopened" / "Locked" labels got a test of their own.
- **Tests:** 434 (389 + 44 browser on each database, 1 skipped on each); coverage 98.49 % on
  SQLite and 98.47 % on PostgreSQL (was 98.43 %).
- No page, number, permission, URL, download or email changed; SQLite and `make run` work as
  before.

## 4.7 – Refactor R4a – Package updates, pre-commit checks, GitHub Actions CI

Safety rails around the code, with no change in how the app looks or behaves
([D-187](docs/decisions/D-187-refactor-r4a-package-updates-pre-commit-and-ci.md), T-338 … T-341). No migration.
- **Follow-up (after `68d2cef`):** the Playwright update needs its own new test browser, so
  `make test` failed on the owner's Mac with 43 "Executable doesn't exist" errors until
  `uv run playwright install chromium` was run. `scripts/test_all.sh` and `make e2e` now check
  for the test browser first (`scripts/check_browser.py`) and stop with one line naming that
  command (T-341); README, testing guide and the updating-packages runbook say so.
- **Python packages updated** in `uv.lock`, still Django 5.2 LTS and Python 3.13:

  | Package | Before | After |
  |---|---|---|
  | argon2-cffi-bindings | 26.1.0 | 26.2.0 |
  | asgiref | 3.12.1 | 3.13.0 |
  | coverage | 7.16.2 | 7.18.0 |
  | django | 5.2.18 | 5.2.20 |
  | django-axes | 8.3.1 | 9.1.0 |
  | faker | 40.43.0 | 40.69.0 |
  | packaging | 26.3 | 26.4 |
  | playwright | 1.64.0 | 1.65.3 |
  | pytest | 9.1.1 | 9.2.0 |
  | python-slugify | 9.1.3 | 9.2.1 |
  | ruff | 0.17.1 | 0.17.6 |
  | sqlparse | 0.6.0 | 0.6.1 |
  | time-machine | 3.5.1 | 3.6.0 |
  | tzdata | 2026.5 | 2026.6 |

  django-axes 9 is a major version: it brings no migration and no change to a setting or
  default the app uses, and the lockout tests pass unchanged. `pyee` and `typing-extensions`
  are no longer needed by the other packages. New, for development only: `pre-commit` 4.7.0
  (with the packages it needs).
- **Known vulnerabilities:** none found before the update, none after (`pip-audit`); new
  `make audit`.
- **Vendored front-end files: unchanged.** HTMX 2.0.11 and Inter 4.1 are the latest. Bootstrap
  5.3.9 and Chart.js 4.6.x contain no security fix and no fix for a part the app uses, and
  Bootstrap 5.3.9 changes the styling of time fields, so 5.3.8 and 4.5.1 stay; Lucide stays at
  0.460.0 (icons only). No security advisory applies to the vendored versions.
- **Pre-commit checks** (`make hooks` turns them on): refuses `.env`, `*.sqlite3`, `backups/`
  and anything that looks like a secret key or password; Ruff lint and format; merge-conflict,
  large-file and whitespace checks (never in templates or vendored files).
- **GitHub Actions** (`.github/workflows/ci.yml`): on every push and pull request, the same
  checks, a secrets scan of the history, and the whole `scripts/test_all.sh` including the
  browser tests; a separate vulnerability check, also weekly. No secrets needed, nothing
  uploaded, read-only permission, every action pinned. A status badge is in the README.
- Three test files were put into Ruff's format (line breaks only).

## 4.6 – Change 15 (UI-2) – Smooth interactions, Part B

Four helpers on top of Part A, with no change to deadlines, statuses, approvals, permissions,
payroll, numbers, downloads, emails or URLs (T-328 … T-337). No new library, no migration.
- **Copy last week's rows** ([D-183](docs/decisions/D-183-change-15-copy-last-weeks-rows.md)): on an
  empty week, one button adds last week's rows (project + task, categories) — never hours;
  rows that can't be booked any more are left out and named.
- **Fill across** ([D-184](docs/decisions/D-184-change-15-fill-across-the-weekdays.md)): "Copy to other
  weekdays" in a day's box copies its time to Monday–Friday, skipping a day when the row
  already has time there or the copy would break a rule that day (the saving rule decides),
  and says which days were filled and skipped. Works in a manager's edit too.
- **Command palette** ([D-185](docs/decisions/D-185-change-15-command-palette.md)): ⌘K / Ctrl+K or the
  Search button finds pages, your weeks, projects and — managers their tree, admins everyone,
  payroll through the pay register — people. It only links to pages the person may already
  open; a test opens every result for every role.
- **Phone day view** ([D-186](docs/decisions/D-186-change-15-phone-day-view.md)): below 576 px the weekly
  grid shows one day at a time with previous / next day and the week total always in view;
  the same fields and rules.
- **Part A's safety nets apply to all four:** the unsaved-changes question, the login page
  when the login has expired, and the autosave rules. One more hole closed: a click or Back
  while a save is still on its way is no longer taken for "saved".
- Both row helpers only change the week as typed; nothing is saved until the week is saved.

## 4.5 – Change 15 (UI-2) – Smooth interactions, Part A

The app feels continuous, with no change to deadlines, statuses, approvals, permissions,
payroll, numbers, downloads, emails or URLs (T-312 … T-327). No new library, no migration.
- **No full page reloads** ([D-179](docs/decisions/D-179-change-15-pages-without-a-reload.md)): sidebar
  and in-page links and forms swap only the main content; the sidebar and top bar stay; the
  active item, breadcrumbs, title, address, Back / Forward, deep links and reload keep working;
  charts, theme and toasts work after every swap. Downloads, Log out and the Admin load the
  ordinary way. Every page script is now loaded once and starts through `TS.onPage`.
- **Transitions** ([D-180](docs/decisions/D-180-change-15-motion-tokens-and-transitions.md)): motion
  tokens; a new page fades in, dialogs and menus fade in, toasts slide, the sidebar's collapse
  glides; all off with reduced motion.
- **Autosave** ([D-181](docs/decisions/D-181-change-15-autosave-on-the-weekly-grid.md)): the employee's
  own open week saves itself as a draft about 1.5 s after a change, with Save draft's checks
  and a "Saving… / Saved at 10:42 AM / Could not save" note. Never a submit, never on a
  submitted, locked or approved week, never on a manager's edit, never an email. Audit: nothing
  for a draft (as Save draft); on a reopened week one UPDATE row per changed save, marked
  `autosave`. Save draft and Submit stay and work without JavaScript.
- **Keyboard** ([D-182](docs/decisions/D-182-change-15-keyboard-in-the-grid-and-shortcuts-help.md)):
  arrow keys, Home and End between grid cells; Enter opens a day; Esc closes dialogs and menus;
  `?` (or the user menu) opens "Keyboard shortcuts".
- **When things go wrong** (added after the owner's review, D-179): with unsaved changes the
  browser's Back / Forward ask first, on your own week (after trying to save) and on a
  manager's edit; when the login has expired, a link, a button, Back, the autosave, the day
  summary, row actions and the project search all lead to the login page and back to the same
  page — the login page is never drawn inside the week, and the autosave note gives the
  reason; 404 shows inside the layout, a failing page opens the real error page, a failing
  save says so and leaves the page as it is.
- **Behaviour that changed on purpose:** leaving your own week no longer asks about unsaved
  changes, because it saves itself first (T-167 updated); a manager's edit still asks.
- **Docs:** the wording about "the same floor as payroll" in D-177 was corrected; the Change 14
  commit ids are filled in.

## 4.4 – Change 14 (UI-1) – New visual design, Part B

The new look on every remaining page, with no change in behaviour, permissions, URLs, numbers,
downloads or email wording ([D-178](docs/decisions/D-178-change-14-part-b-one-page-width-filter-bar-admin-and-emails.md), T-308 … T-311).
- **One page width:** every page starts at the same left edge beside the sidebar and has the
  same maximum width (1400 px); the content no longer jumps sideways between pages.
- **Filter bar:** the filters of Project hours, Project budget, Team and Payroll are one row
  with one label style and the Apply button next to them. The top bar says
  "Reports › Project hours"; the small "Reports" line above the heading is gone.
- **Every other page** uses the shared components: My timesheets, requests, Team and a team
  member, both reports (summary tiles), Payroll (pay periods, register, pending, corrections),
  Profile (an ordinary page now), 403 / 404; breadcrumbs on detail pages; empty states.
- **Django Admin:** indigo, Inter, the "T" logo and the app's light / dark theme
  (`static/css/admin.css`, tokens only); its pages are otherwise unchanged.
- **500 page and emails:** the brand colour and font, written inline from the tokens; the 500
  page also has a dark version. Email wording is unchanged.
- The screenshot tool also takes the reports, a change request and more Admin pages.
- No migration, no new vendored asset. 394 tests (365 + 29 browser); coverage 98.36 % → 98.38 %.

## 4.3 – Change 14 (UI-1) – New visual design, Part A

A new look with no change in behaviour ([D-176](docs/decisions/D-176-change-14-design-system-sidebar-layout-and-dark-mode.md),
[D-177](docs/decisions/D-177-change-14-week-tiles-approvals-counts-waiting-for-you.md), T-296 … T-307). Part B (every other page, the Django Admin, the
emails) is 4.4.
- **Design system:** all colours, sizes, spacing, shadows and the focus ring are tokens in
  `static/css/tokens.css`, light and dark; `theme.css` uses only tokens. Indigo brand colour.
  Inter font and Lucide icons, vendored with their licences (SIL OFL 1.1, ISC).
- **Layout:** a left sidebar grouped My work / Team / Reports / Payroll / Admin (only what the
  person may open), collapsible on desktop, a slide-in menu on phones; a compact top bar with
  the breadcrumb and the user menu (Profile, Theme, Log out).
- **Dark mode:** follows the system; System / Light / Dark in the user menu, remembered per
  browser. Charts follow the theme.
- **Components** styled once: buttons, fields, the project search box, cards and stat tiles,
  badges, tables, filter tabs, dialogs, empty states, pagination, loading bar; **messages are
  toasts** instead of banners at the top of the page.
- **Style guide** at `/styleguide/` (admins only): every token, icon, component and status
  badge in light and dark.
- **Reworked pages:** the weekly grid, Approvals (list and person), the Dashboard.
- **Small additions:** today's column and four summary tiles on the weekly grid; count tiles
  and on-screen filter tabs on Approvals; "Waiting for you" on the Dashboard of people who
  approve others.
- No migration. 390 tests (362 + 28 browser); coverage 98.34 % → 98.36 %.

## 4.2 – Change 13 – Email notifications

Email, tested locally with Mailpit; nothing ever leaves this Mac ([D-175](docs/decisions/D-175-change-13-email-notifications-local-only.md), FR-14,
T-271 … T-295).
- New app **notifications** (`apps/notifications`): nine emails from templates (plain text +
  HTML) — Friday reminder, Submitted, Team member submitted, Edited and resubmitted, Approved,
  Rejected, Unlocked, Change request raised, Edited by your manager; never pay data.
- Sent only after the action commits, at most once per email (the **email log** with a unique
  key per email and recipient); a mail failure is logged, never blocks or undoes the action.
- Off by default (`NOTIFICATIONS_ENABLED`); the Terminal by default; only a mail server on this
  Mac (Mailpit) is allowed unless `EMAIL_ALLOW_EXTERNAL=True` (system check
  `notifications.E001`); only `COMPANY_EMAIL_DOMAIN` addresses of active employees.
- `manage.py send_timesheet_reminders` (`--dry-run`, `--now`, `--scheduled`), audited (new audit
  action NOTIFY); `scripts/launchd/com.timesheet.reminders.plist` (not installed);
  `make reminders-dry-run`, `make reminders`.
- Admin → **Email logs** (read-only) with **Send reminders now** and **Preview emails**.
- `seed_demo`, `import_employees`, `sync_payroll` and `build_registers` never send email.
- Migrations: `notifications/0001_initial` (the email log), `audit/0003_notify_action` (a new
  choice; no data change).
- 375 tests (350 + 25 browser); coverage 98.27 % → 98.34 %.

## 4.1 – Refactor R3 – Documentation

Docs only; no code, template, migration or settings change.
- `docs/BUILD_GUIDE.md` split into [architecture](docs/architecture.md),
  [requirements](docs/requirements.md), [decisions](docs/decisions/README.md) (one file per
  decision, D-01 … D-174), [testing](docs/testing.md) (one table, T-01 … T-270),
  [runbooks](docs/runbooks/) and [user guides](docs/user-guides/); the guide stays as the
  historical build log with links to the new pages.
- New CHANGELOG, [CONTRIBUTING](CONTRIBUTING.md) and [LICENSE](LICENSE); a short README;
  CLAUDE.md points future work at the new docs.

## 4.0 – Refactor R2 – Own apps; everything in apps/

No change in behaviour ([D-174](docs/decisions/D-174-refactor-r2-own-apps-everything-in-apps.md)).
- New apps **projects** (projects, tasks, allowed tasks, budgets), **compensation** (pay records,
  the Pay pages and Pay CSV, who may see pay and costs) and **reports** (Project hours and
  Project budget with their downloads).
- Every app lives in `apps/` and is imported as `apps.<app>`, keeping its label, so tables,
  migrations and audit names are unchanged. Each app has its own templates and static files.
- Four state-only migrations (`projects/0001`, `timesheets/0010`, `compensation/0001`,
  `directory/0004`) move models without touching a table or a row.
- Admin pages for projects and tasks moved to `/admin/projects/…`; JS files are served from
  `/static/<app>/…`.
- Same 350 tests; coverage 98.25 % → 98.27 %.

## 3.9 – Refactor R1 – Code layout

No change in behaviour ([D-173](docs/decisions/D-173-refactor-r1-the-code-layout.md)).
- Settings package `config/settings/` (base, local — the default — test, and an unused
  production skeleton).
- View packages (`apps/timesheets/views/`, `apps/analytics/views/`); the largest services became
  packages that re-export their public names; "who still has to approve" moved to
  `apps/timesheets/services/pending.py`.
- Tests grouped by app (`tests/<app>/unit`, `tests/<app>/integration`, `tests/site/`, one
  browser-test file per area); a `Makefile` with everyday commands.
- Same 350 tests; coverage 98.24 % → 98.25 %.

## 3.8 – Change 12 – Employee pay, project budgets and labour cost

D-166 – D-172, T-258 – T-270. Migrations `directory/0003_payrecord`, `timesheets/0009_project_budget`.
- HR records each person's **pay** in Admin (admins only): Salaried (annual salary + an hourly
  rate, suggested as salary ÷ 2,080) or Hourly, from an effective date. Pay is history: every
  change or correction is a new record; back-dating re-prices work; every change is audited.
- Admin-only **Pay CSV** export and import (preview, line-numbered errors, all-or-nothing).
- Projects get an optional **budget** and a "costs count from" date.
- New **Reports → Project budget** for managers (their tree), payroll and HR (everyone): budget,
  cost to date, remaining, % used, status; cost by team or manager, task, pay type, pay period
  and employee; the **Rate missing** list. Approved hours only; overtime at the same rate.
- Two downloads: the costs file (Excel / CSV) and the hours file.

## 3.7 – Change 11b – Only the report filters that make a difference

D-165, T-254 – T-257. No migration.
- On Project hours a manager sees **People** only when someone under them manages people, and
  **Group by** only when both team and manager would make a difference; the Excel skips the
  same tabs. An address with an option that isn't offered falls back to the default.

## 3.6 – Change 11 – Reports → Project hours

D-160 – D-164, T-244 – T-253. No migration; new package `openpyxl`.
- New **Reports** menu for everyone: **Project hours** with Period, Projects and Hours filters
  kept in the address. Employees see their own hours; managers their tree; directors all their
  managers' groups; admins everyone.
- Summary, by project (chart), by task, project × task, by week, non-project time; for managers
  by team or manager (own group and roll-up) and by employee.
- Excel and CSV downloads, formula-safe and audited; the same numbers from one service.

## 3.5 – Change 10b – Project I-codes and project search

D-155 – D-159, T-238 – T-243. Migration `timesheets/0008_project_i_codes`.
- Project codes **I-001, I-002, …** assigned by the app, never reused or edited; existing PRJ-xxx
  codes renamed to I-xxx. Charge codes become I-001-DEV.
- The project drop-down is a **search box** (I-code or name, keyboard friendly) with **Your
  recent projects** first, everywhere a week is edited.

## 3.4 – Change 10 – Project tasks and charge codes

D-148 – D-154, T-227 – T-237. Migrations `timesheets/0006_tasks`, `0007_default_tasks`.
- Project work is booked to a project **and a task** (9 standard tasks; admins add more and
  deactivate instead of deleting); each project has **Allowed tasks**.
- The **charge code** (project + task) is shown on every grid row; older work without a task
  shows "Task not recorded".
- Dashboard and Team add hours by task and by charge code. Payroll unchanged.

## 3.3 – README and first-run checks

D-145 – D-147, T-225, T-226.
- README starts with a 10-minute Quick start.
- `doctor.sh` answers "Ready to RUN" and "Ready to BUILD" separately and works on Linux.
- The example `DJANGO_SECRET_KEY` (or one under 50 characters) is refused for daily use, and
  `seed_demo` refuses the example `DEMO_PASSWORD`.

## 3.2 – Change 9 – Managers decide everyone

D-139 – D-144, T-217 – T-224. No migration.
- Managers can **edit, approve or reject** everyone whose weeks are submitted **or locked**;
  approving a locked week asks for a confirmation and marks it "Not submitted by employee" (still
  missed). Reopened weeks wait for the employee.
- A register is **Ready only when everyone is approved**; the deadline is a reminder (Overdue).
- New **Pending approvals by manager** page and CSV for payroll and HR.

## 3.1 – Change 8 – Pay period register

D-132 – D-138, T-203 – T-216. Migration `payroll/0003`.
- Each ended pay period has a **register** (one line per employee, carry-forward columns, pay
  total): Open → Ready → **Finalize & export** (one batch) → **Mark as paid**.
- Register CSV, Detailed CSV and "Download all periods"; the old any-time Export button is gone.
- `build_registers` for earlier exports; Approvals shows the approval deadline and Overdue.

## 3.0 / 2.9 – Changes 6 and 7 – Optional reason; edit or delete a whole row

Change 6: D-128, T-187 – T-190; migration `timesheets/0005`. Change 7: D-129 – D-131,
T-191 – T-202.
- The reason on a time slot is optional; read-only views show it only when entered.
- Each editable grid row has a **⋮** menu to change its project / category or delete it; nothing
  is saved until the week is saved.
- `/static/` files are revalidated on every page load.

## 2.8 – Change 5 – Easier multiple time slots

D-127, T-183 – T-186. No migration.
- "+ Add row" for an existing row points at it; a cell with slots opens with them listed plus an
  empty new one; cells show "8.00 · 2 slots".

## 2.7 – Change 4 – Automatic pay adjustments

D-118 – D-126, T-173 – T-181. Migration `payroll/0002_settled_weeks_and_adjustments`.
- A corrected week that was already exported or paid is **SETTLED**; the difference becomes a
  **pay adjustment** carried forward to the next pay run; Corrections shows each one;
  `sync_payroll` creates missing ones.

## 2.6 / 2.5 – Changes 2 and 3 – Weekly grid; Sunday-to-Saturday week

Change 2: D-106 – D-110, T-160 – T-167. Change 3: D-111 – D-117, T-168 – T-172.
- Timesheets are a **weekly grid** with time slots in an accessible dialog, used everywhere a week
  is shown.
- Weeks run **Sunday → Saturday**; the Saturday 12:00 deadline is the week's last day; pay periods
  are anchored on Sunday 2026-01-04 and a non-Sunday anchor stops the app.

## 2.4 – Change 1 – Modern UI

D-100 – D-105, T-157 – T-159.
- One theme stylesheet (`static/css/theme.css`), a shared status badge, chart colours from the
  theme, and a screenshot tool for visual review. Behaviour unchanged.

## 2.3 – Version 1 – Phases 0–12

D-23 – D-99, T-01 – T-156.

| Phase | What | Commit |
|---|---|---|
| 0 | Environment check (`doctor.sh`) | `f734ae0` (starter kit) |
| 1 | Project scaffold, two databases, Argon2, test setup | `9a54543` |
| 2 | Data model, `import_employees`, `seed_demo`, view-only admin | `ca271e8` |
| 3 | Login, sign-up with directory check, axes lockout | `09cc388` |
| 4 | Layout, profile and permissions | `8c00a4b` |
| 5 / 5b | Weekly timesheet, deadline, validation; start/end times, reasons, Break | `79d8314`, `abce157` |
| 6 | Change requests, unlock, Edit directly | `c7a2ea6` |
| 7 | Biweekly approvals, reject, unlock, bulk approve | `b46bb87` |
| 8 | Payroll database, publish/supersede, export, sync, backup | `e1833ba` |
| 9 | Personal analytics dashboard | `1ca56d5` |
| 10 | Team (hierarchy) analytics | `31aa771` |
| 11 | Admin polish: audited edits, deactivate, password reset, CSV | `f8513b8` |
| 12 | Full test pass, e2e, hardening, README | `bad0b31` |

## 2.2 – Decisions log

D-01 – D-22. A decisions log settling the open points of the spec review.

## 2.0 – 2.1 – Starter kit

The build guide (Python + Django; separate payroll database; Argon2 passwords; the testing plan;
bigger demo data; notifications out of scope), `CLAUDE.md`, settings, `doctor.sh` and the core
employees file.
