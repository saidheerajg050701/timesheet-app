-- Runs once, the first time the PostgreSQL container starts with an empty volume
-- (Refactor R4b, D-189). The image itself creates the main database (POSTGRES_DB); this adds
-- the payroll database next to it: the app keeps payroll records in a database of their own
-- (D-65). Both are in "C" sort order because compose.yaml starts PostgreSQL that way (D-188).
CREATE DATABASE timesheet_payroll;
