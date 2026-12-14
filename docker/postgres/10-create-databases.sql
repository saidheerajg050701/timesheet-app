-- Runs once, the first time the PostgreSQL container starts with an empty volume (D-189), and in
-- GitHub's tests. It makes the two databases and two logins for each (D-205, D-208):
--
--   timesheet          everything but payroll and pay
--   timesheet_payroll  pay (salaries, hourly rates, pay history), approved hours, registers
--
-- The OWNER of a database builds its tables (migrations) and makes backups; the APP login, which
-- the app runs with, may only read and write rows. Which rows exactly is set by the app after
-- every migration (apps/directory/services/db_logins.py), not here. Neither database's logins can
-- open the other one. The names and passwords come from docker.env. Both databases are in "C"
-- sort order because the server was set up that way (D-188).
--
-- Local development and tests only: CREATEDB lets the owners make the tests' own databases, and
-- each owner may act as its app login (SET ROLE), so the tests run with the app's rights. A
-- company server leaves both out (docs/runbooks/backup-restore.md, "On a company server").
\getenv main_owner MAIN_DB_OWNER
\getenv main_owner_password MAIN_DB_OWNER_PASSWORD
\getenv main_app MAIN_DB_USER
\getenv main_app_password MAIN_DB_PASSWORD
\getenv payroll_owner PAYROLL_DB_OWNER
\getenv payroll_owner_password PAYROLL_DB_OWNER_PASSWORD
\getenv payroll_app PAYROLL_DB_USER
\getenv payroll_app_password PAYROLL_DB_PASSWORD

\if :{?main_owner}
  CREATE ROLE :"main_owner" LOGIN CREATEDB PASSWORD :'main_owner_password';  -- no-secrets: allow (a variable)
  CREATE ROLE :"main_app" LOGIN PASSWORD :'main_app_password';  -- no-secrets: allow (a variable)
  CREATE ROLE :"payroll_owner" LOGIN CREATEDB PASSWORD :'payroll_owner_password';  -- no-secrets: allow (a variable)
  CREATE ROLE :"payroll_app" LOGIN PASSWORD :'payroll_app_password';  -- no-secrets: allow (a variable)
  GRANT :"main_app" TO :"main_owner" WITH INHERIT FALSE, SET TRUE;
  GRANT :"payroll_app" TO :"payroll_owner" WITH INHERIT FALSE, SET TRUE;
  CREATE DATABASE timesheet OWNER :"main_owner";
  CREATE DATABASE timesheet_payroll OWNER :"payroll_owner";
  REVOKE CONNECT ON DATABASE timesheet FROM PUBLIC;
  REVOKE CONNECT ON DATABASE timesheet_payroll FROM PUBLIC;
  GRANT CONNECT ON DATABASE timesheet TO :"main_app";
  GRANT CONNECT ON DATABASE timesheet_payroll TO :"payroll_app";
\elif :{?main_app}
  \echo 'docker.env is from Change 16: one login for each database, which owns it, too.'
  \echo 'Copy the database lines from docker.env.example to get owner and app logins (docs/runbooks/docker.md).'
  CREATE ROLE :"main_app" LOGIN CREATEDB PASSWORD :'main_app_password';  -- no-secrets: allow (a variable)
  CREATE ROLE :"payroll_app" LOGIN CREATEDB PASSWORD :'payroll_app_password';  -- no-secrets: allow (a variable)
  CREATE DATABASE timesheet OWNER :"main_app";
  CREATE DATABASE timesheet_payroll OWNER :"payroll_app";
  REVOKE CONNECT ON DATABASE timesheet FROM PUBLIC;
  REVOKE CONNECT ON DATABASE timesheet_payroll FROM PUBLIC;
\else
  \echo 'docker.env is from before Change 16: one login for both databases.'
  \echo 'Copy the database lines from docker.env.example to give each database its own logins (docs/runbooks/docker.md).'
  CREATE DATABASE timesheet_payroll;
\endif
