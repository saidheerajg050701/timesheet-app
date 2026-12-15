# Demo data

`seed_demo` builds a realistic fake company so every page has data from the first login. It
always builds the **same** company (fixed random seed 2026; dates relative to today), so tests and
screenshots are repeatable. The code is in `apps/directory/services/demo/`.

## Commands

```bash
uv run python manage.py seed_demo            # ~50 employees, 12 weeks of history
uv run python manage.py seed_demo --large    # ~500 employees, 52 weeks (performance testing)
uv run python manage.py import_employees your_file.csv   # create/update employees (CSV or Excel); more: real-data-import.md
uv run python manage.py createsuperuser      # an admin login for an existing directory admin (asks for the employee code)
```
- `seed_demo` **refuses** when the database already has data — it never overwrites anything.
- It refuses an empty `DEMO_PASSWORD`, the example value from `.env.example`, and a password
  Django's rules reject ([D-146](../decisions/D-146-seed-demo-refuses-the-example-demo-password.md)).
- Every demo login uses the `DEMO_PASSWORD` from `.env` (stored only as an Argon2 hash).
- Rows the seed creates are audited with `system_actor="seed_demo"`; seeded human decisions name
  the manager as the actor ([D-14](../decisions/D-014-auditlog-actor-becomes-nullable-plus-a-new.md)).

## What gets created

| Item | What |
|---|---|
| Employees | ~50 across 6 departments and 9 teams, 4 management levels: the 13 core people in `data/employees_core.csv` plus generated staff (Faker) under the core managers |
| Login accounts | every active employee except the 3 sign-up test people |
| Projects | 8 with made-up **company codes, not in order** ([D-217](../decisions/D-217-change-20-the-companys-project-codes.md)): **I-4711 Customer Portal, I-0457 Mobile App, I-9034 Data Warehouse, I-2203 Cloud Migration, I-6150 Service Desk Upgrade, I-1388 CRM Rollout, I-8027 Internal Operations** and **I-3592 Legacy Billing (closed)**, inactive; each with realistic **allowed tasks**. Plus **Warehouse Audit**, added by an Operations analyst from their week as "Other" (**Code pending**, the standard tasks, a day of hours in the last finished week): it waits in Admin → Projects → **Projects to review** ([D-218](../decisions/D-218-change-20-add-a-missing-project.md), [D-219](../decisions/D-219-change-20-hr-reviews-and-merges-projects.md)) |
| Tasks | the 9 standard tasks (PLN, DES, DEV, TST, REL, SUP, SEC, DOC, MTG); each project entry is booked to a task its project allows and the person's team usually does ([D-154](../decisions/D-154-demo-tasks-seed-demo.md)). Plus **Data migration**, added by a Data analyst from their week as "Other" on one of the team's projects (**Code pending**, allowed on that project only, a day of hours in the last finished week): it waits in Admin → Projects → Tasks → **Tasks to review** ([D-224](../decisions/D-224-change-21-add-a-missing-task.md), [D-225](../decisions/D-225-change-21-hr-reviews-and-merges-tasks.md)) |
| Timesheet history | the **6 finished pay periods** (12 weeks; 26 periods with `--large`) plus week 1 of the current period when today is in its week 2 ([D-27](../decisions/D-027-seed-history-is-aligned-to-pay-periods.md)). Mostly on time, some late, a few missed; work rows with realistic times (first start 08:00–09:30), a reason and a 30–60 minute lunch Break; leave as hours; public holidays named |
| Scenarios | one **rejected** period and one **open change request** (Platform team), one **manager edit** on request (Operations team) |
| Approvals | every older period is fully approved — locked weeks too, through the real approvals service, so they stay "not submitted by employee" ([D-144](../decisions/D-144-seed-change-9.md)). The **most recent finished period stays pending**, to try Approvals |
| Payroll database | filled after the main data is saved ([D-73](../decisions/D-073-seed-demo-fills-payroll-after-the-main.md)): the older periods' registers **finalized & paid** (by `payroll@`), the next one **finalized**, the newest approved period left to finalize; plus one **correction** (a week first paid one hour short, then corrected → a pay adjustment carried forward) |
| Pay | everyone has a pay record from the start of the history (or their hire date): salaried by job title (hourly rate = salary ÷ 2,080) or hourly for some titles; `dev1@` gets a 6 % raise part-way; **one Data-team person has no pay** ("Rate missing") ([D-172](../decisions/D-172-demo-pay-and-budgets.md)) |
| Budgets | the seven open projects have budgets set from their approved cost so far, so the demo shows **On track**, **At risk** and **Over budget**; I-3592 (closed) and Warehouse Audit have none |

If the payroll part fails, the main data is kept and the summary says to run
`uv run python manage.py sync_payroll`.

## Logins

All use your `DEMO_PASSWORD`.

| Email | Who | Role(s) |
|---|---|---|
| `hr@yourcompany.com` | Lena Ortiz | Admin (Django Admin, everyone; approves the CEO) |
| `ceo@yourcompany.com` | Asha Rao | Admin + top-level manager (whole company) |
| `eng.director@yourcompany.com` | Mark Lee | Manager of managers |
| `eng.manager@yourcompany.com` | Priya Shah | Manager (approvals, change requests) |
| `dev1@yourcompany.com`, `dev2@yourcompany.com` | John Kim, Sara Ng | Employees |
| `ops.manager@yourcompany.com` | Tom Hall | Manager of a second team |
| `payroll@yourcompany.com` | Nina Patel | Payroll only |
| `finance.manager@yourcompany.com` | Omar Diaz | Payroll + manager |

### For trying sign-up

Creating a login needs email: in Docker it is on (read the mail at http://127.0.0.1:8025);
elsewhere turn it on first ([email testing](email-testing.md)). On the login page choose
**Create your login** and type an address — the page answers the same every time:

| Address | Expected email |
|---|---|
| `qa1@`, `ops1@`, `ops2@yourcompany.com` | ✅ "Create your Timesheets login" with a link to choose a password |
| `dev1@yourcompany.com` (has a login) | ✅ "You already have a Timesheets login", pointing to "Forgot your password?" |
| `former@yourcompany.com` (inactive), `nobody@yourcompany.com` | ❌ none |

HR can also send an invitation from the person's page in Admin → Employees
([HR guide](../user-guides/hr-admin.md#logins-and-invitations)).

## Start over with fresh demo data

This replaces **all** data in the app. Back up first, then empty both databases and build the
demo company again:
```bash
make backup                                   # both databases, backups/postgres/<date-time>/
docker compose down --volumes                 # the Docker database's data is gone after this
docker compose up -d --build
docker compose exec web python tasks.py demo
```
(Working on the code with `make run`: the same `docker compose down --volumes`, then `make run`
and `make demo`.) A backup brings the old data back: `make restore BACKUP=backups/postgres/<date-time>`.
