-- Runs once, the first time the PostgreSQL container starts with an empty volume (D-189), and in
-- GitHub's tests. It makes the two databases and a login for each (Change 16, D-205):
--
--   timesheet          everything but payroll — salaries and hourly rates are in HERE
--   timesheet_payroll  the approved hours and registers payroll works with
--
-- Neither login can open the other's database. The names and passwords come from docker.env.
-- Both databases are in "C" sort order because the server was set up that way (D-188).
-- CREATEDB is for the tests, which make databases of their own; a real server leaves it out.
\getenv main_user MAIN_DB_USER
\getenv main_password MAIN_DB_PASSWORD
\getenv payroll_user PAYROLL_DB_USER
\getenv payroll_password PAYROLL_DB_PASSWORD

\if :{?payroll_user}
  CREATE ROLE :"main_user" LOGIN CREATEDB PASSWORD :'main_password';  -- no-secrets: allow (a variable)
  CREATE ROLE :"payroll_user" LOGIN CREATEDB PASSWORD :'payroll_password';  -- no-secrets: allow (a variable)
  CREATE DATABASE timesheet OWNER :"main_user";
  CREATE DATABASE timesheet_payroll OWNER :"payroll_user";
  REVOKE CONNECT ON DATABASE timesheet FROM PUBLIC;
  REVOKE CONNECT ON DATABASE timesheet_payroll FROM PUBLIC;
\else
  \echo 'docker.env is from before Change 16: one login for both databases.'
  \echo 'Copy the database lines from docker.env.example to give payroll its own (docs/runbooks/docker.md).'
  CREATE DATABASE timesheet_payroll;
\endif
