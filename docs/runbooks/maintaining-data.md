# Maintaining the data

How HR keeps the app's people, teams, projects, tasks and pay up to date by uploading Excel or CSV
files — no developer needed. In the app this guide is at **Admin → Data uploads → How to keep the
data up to date**. Employees create their own login and enter their time; you keep the lists
behind it current.

## Where

Open **Admin** and click **Data uploads** at the top. There is a card for each kind of file, in the
order they build on each other: **Teams**, **People**, **Projects**, **Tasks** and **Pay**. Each
card shows the last upload — when, by whom and what it did — and three buttons.

![Admin → Data uploads: a card for each kind of file, with its last upload](../../apps/directory/static/directory/guide/data-uploads.png)

- **Download current data** gives an Excel file with everything the app has for that kind, in
  exactly the columns an upload reads. It is the easiest way to make a change.
- **Upload** opens the page where you send a file back.
- **Empty template** gives the columns with made-up example rows.

Pay is only for HR admins with pay access, and every pay download is recorded in **Pay views**.

## How every upload works

1. Click **Download current data** on the card.
2. Open the file in Excel and make your changes: add a line, change a cell, or change a date. Leave
   the column names in the first line as they are.
3. Save it as `.xlsx` (or as CSV UTF-8).
4. Click **Upload**, choose the file and press **Check file**.
5. The app shows every problem with its line number, or exactly what the file would change.
   **Nothing has changed yet.**
6. If the app warns about a big change, read the warning and tick **I have checked this**.
7. Press **Confirm import**. The whole file is imported, or nothing of it.

Uploading the same file twice is safe: it updates and never adds anything twice. A file you
downloaded and upload back unchanged says **"The app already has exactly this"**.

**Your own file works too.** A file from another system may have other column names, like
"Project" instead of `name`. After the upload the app shows each column of your file with its
first values: choose which field each one holds, or **Ignore**. The app remembers your choice for
the next file of that kind and goes straight to the check. **Change column matching** on the check
page opens the choice again.

![Matching a file's own column names to the app's fields](../../apps/directory/static/directory/guide/upload-match.png)

## The monthly routine

Once a month, or after each payroll run:

1. **People:** download, compare with your HR system (new joiners, leavers, new managers, job
   titles), upload the changes.
2. **Projects:** add new projects with their company code, close finished ones (`active` =
   false), and set budgets.
3. **Tasks:** only if your company added tasks of its own.
4. **Pay:** add the month's pay changes.
5. Open **Upload history** and check that each upload says **Imported**.
6. Open **Projects to review** and **Tasks to review** (Admin → Projects): projects and tasks that
   employees added while entering time wait there for their code.

## A new joiner

1. **People → Download current data.**
2. Add a line: `employee_code`, `email` (the company address), `first_name`, `last_name`,
   `hire_date` (the first working day), and if you know them `team`, `manager_code` and
   `job_title`.
3. Upload it and confirm.
4. The new person goes to the login page, chooses **Create your login** and types their company
   email. They get a link and choose a password. You don't send anything.
5. If they will be paid by the hour or need a salary for project costs, add a line to the **Pay**
   file too.

## A leaver

1. **People → Download current data.**
2. On their line, type the last working day in `end_date`. Leave `status` empty, or write
   `inactive`.
3. Upload it. The check lists them under **Employment ends** (a date that has passed) or **Leaving
   later** (a date still to come: they stay active until then).
4. Confirm. From their last day they can't log in, and hours typed after it count nowhere.

When someone leaves and nobody else reports to their manager any more, the check warns about it:
see "When the check warns" below.

## A new project or task

- **A project:** **Projects → Download current data**, add a line with `name`, the company's
  `code` (like I-4711), and if you like `budget`, `costs_from` and `allowed_tasks` (task codes like
  `DEV;TST`; empty means the standard tasks). Upload and confirm.
- **A project an employee added** shows **Code pending** until it has its code. Type its code in
  the same file, on a line with exactly its name: the project gets the code.
- **A task:** **Tasks → Download current data**, add a line with `name` and the company's `code`
  (like DM). `standard` true means every new project starts with it. To put a task on every
  existing project, use **Admin → Projects → Tasks → Tasks to review → Make available on all
  projects**.
- **Close a project or task** by writing `false` in `active`. People can't book it any more, and
  its hours stay where they are.

## A new manager

1. **People → Download current data.**
2. On the line of each person who now reports to the new manager, change `manager_code` to the new
   manager's `employee_code`.
3. Upload and confirm. The new manager now sees these people under **Team** and in **Approvals**.
   Their own line needs no change.

The app refuses a loop, like two people managing each other, and says on which line.

## A pay change

1. **Pay → Download current data.** It has one line per person and date: the pay that applies from
   that date.
2. **Add a line** for the person with the new `effective_from` date and the new amount. Never
   change an old line: pay history is kept, and an upload only ever adds.
3. Upload and confirm. The check says **New pay record**, or **Correction** when the person already
   has pay on that date (the newer one counts).

Amounts never appear on the check page's lists, in emails or in the upload history.

## When an upload is refused

The page says **Nothing was imported** and lists each problem with its line number, for example
"Line 4: email is required." Fix those lines in your file and upload it again. Nothing of the file
was changed, so you can try as often as you like.

![A refused upload: every problem with its line](../../apps/directory/static/directory/guide/upload-refused.png)

Common causes:

- **A required column is missing.** Choose it on the matching page, or add it to the file.
- **A code doesn't fit the company's format**, or another project or task already has it.
- **A manager_code nobody has.** Add the manager first, or in the same file.
- **The same person, project or task twice in the file.** Keep one line.
- **A date the app can't read.** Write it like 2026-01-31, or use a date cell in Excel.

## When the check warns

Some changes are fine but big. The check then shows them in a yellow box, and you tick **I have
checked this** before **Confirm import** works:

- More than 10 % of the people would end their employment.
- A manager would have nobody reporting to them.
- A project or task that has hours logged would be closed.
- More than 10 % of the projects or tasks would get a different code.

![The check: what the file would do, and a warning to tick](../../apps/directory/static/directory/guide/upload-check.png)

If the warning is what you meant, tick the box and confirm. If not, press **Cancel**, fix the file
and upload it again. The 10 % can be changed by the person who runs the app (the setting
`UPLOAD_WARNING_PERCENT`).

## The upload history

**Data uploads → Upload history** lists every file uploaded: who, when, the file name, the kind, and
how many rows were added, updated, ended and refused. Also listed: files that were only checked
and never imported, and the warnings you ticked.

![The upload history](../../apps/directory/static/directory/guide/upload-history.png)

The file itself can be downloaded from the history for 30 days, then it is removed (the setting
`UPLOAD_FILES_KEEP_DAYS`). A pay file can be opened only by HR admins with pay access, and opening
it is recorded in Pay views.

## Good to know

- **Nobody gets an email** from an upload, and no upload makes a login.
- **Roles** (HR admin, payroll) are never taken from a file. Give them on the person's page in
  Admin → Employees.
- **Excel:** format ID columns as Text before typing, or `0042` becomes `42`. Only the first sheet
  is read. At most 1 MB and 20,000 lines per file.
- **Everything is in the audit log** with your name: each upload, each download and each change.
- The first load of a company's data, with all the details of every column, is in
  `docs/runbooks/real-data-import.md`.
