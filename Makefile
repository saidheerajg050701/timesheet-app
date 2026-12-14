# Everyday commands (D-173). Each one only runs what it says; none deletes or reseeds data
# (`restore` replaces both databases with a backup, after asking). Type `make help` to list them.
# The app needs PostgreSQL (D-206): with no database address set, the tasks that need it start
# the Docker `db` container first (tasks.py database). Each target is the tasks.py task of the
# same name.

.PHONY: help database run test test-fast e2e lint backup restore migrate demo check reminders-dry-run reminders hooks hooks-run audit

help:  ## List the commands
	@grep -E '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-17s %s\n", $$1, $$2}'

database:  ## Start PostgreSQL in Docker for this computer (only when no database address is set)
	uv run python tasks.py database

run:  ## Start PostgreSQL if needed, migrate, then the app on http://127.0.0.1:8000
	uv run python tasks.py run

test:  ## Everything: lint, checks, tests with coverage, browser tests (scripts/test_all.sh)
	bash scripts/test_all.sh

test-fast:  ## Unit + integration tests (no browser)
	uv run python tasks.py test-fast

e2e:  ## Browser tests only
	uv run python tasks.py e2e

lint:  ## Ruff
	uv run ruff check .

hooks:  ## Turn on the checks that run before every commit (once per copy of the repository)
	uv run pre-commit install

hooks-run:  ## Run the pre-commit checks on every file now, and scan the whole history for secrets
	uv run pre-commit run --all-files
	uv run pre-commit run gitleaks-history --hook-stage manual --all-files

audit:  ## Check the installed package versions for known vulnerabilities (pip-audit)
	bash scripts/audit.sh

backup:  ## Back up both databases together into backups/postgres/ (they hold pay: keep them safe)
	uv run python tasks.py backup

restore:  ## Restore both databases from one backup: make restore BACKUP=backups/postgres/<date-time>
	uv run python tasks.py restore $(BACKUP)

migrate:  ## Apply migrations to both databases (main and payroll), as their owners
	uv run python tasks.py migrate

demo:  ## Build the demo company (refuses when there is data already)
	uv run python tasks.py demo

check:  ## Django system check + no forgotten migrations
	uv run python manage.py check
	uv run python manage.py makemigrations --check --dry-run

reminders-dry-run:  ## Who would get this week's timesheet reminder (sends nothing)
	uv run python manage.py send_timesheet_reminders --dry-run

reminders:  ## Send this week's timesheet reminder now (once per person per week)
	uv run python manage.py send_timesheet_reminders
