"""The everyday commands, for any computer (Refactor R4b, D-190).

The same tasks as the Makefile, written in Python so they need no `make`, no bash and no Unix
tools: Windows, macOS and Linux alike, and inside the Docker containers.

    uv run python tasks.py              # lists the tasks
    uv run python tasks.py test         # the same as `make test`
    docker compose exec web python tasks.py demo      # inside Docker

Each task only runs what it says; none deletes or reseeds data. Extra words go to the task's
last command, e.g. `python tasks.py test --browser-channel chrome`. Standard library only, and
every command is run with the Python that runs this file — so it works the same in the
project's own environment (`uv run`) and in a container.
"""

import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
MANAGE = [PYTHON, "manage.py"]
PYTEST = [PYTHON, "-m", "pytest"]
PRE_COMMIT = [PYTHON, "-m", "pre_commit"]

# `test`: the steps of scripts/test_all.sh, in its order (T-354 keeps the two the same). The
# words after "uv run" in that script are the words after the Python here.
TEST_STEPS = (
    ("Test browser (needed for the last step; checked first)", ["scripts/check_browser.py"]),
    ("1/5 Ruff", ["-m", "ruff", "check", "."]),
    ("2/5 No forgotten migrations", ["manage.py", "makemigrations", "--check", "--dry-run"]),
    ("3/5 Django system check", ["manage.py", "check"]),
    (
        "4/5 Unit + integration tests with coverage",
        ["-m", "pytest", "-m", "not e2e", "--cov", "--cov-fail-under=80"],
    ),
    ("5/5 End-to-end browser tests", ["-m", "pytest", "-m", "e2e"]),
)
BROWSER_STEPS = (0, 5)  # the steps that get the extra words (e.g. --browser-channel chrome)

PIP_AUDIT = "pip-audit==2.10.1"  # the same version as scripts/audit.sh


def run(command, **options):
    """Run one command in the project folder; stop the task if it fails. Never through a shell,
    so it behaves the same on every system."""
    print("$", " ".join(str(part) for part in command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, **options)  # noqa: S603
    if done.returncode:
        sys.exit(done.returncode)


def manage(*words):
    run([*MANAGE, *words])


def task_run(extra):
    """Start the app on http://127.0.0.1:8000"""
    manage("runserver", *extra)


def task_test(extra):
    """Everything: lint, checks, tests with coverage, browser tests (as scripts/test_all.sh)"""
    for number, (title, words) in enumerate(TEST_STEPS):
        print(f"==> {title}", flush=True)
        run([PYTHON, *words, *(extra if number in BROWSER_STEPS else [])])
    print("\nAll checks passed.")


def task_test_fast(extra):
    """Unit + integration tests (no browser)"""
    run([*PYTEST, "-m", "not e2e", *extra])


def task_e2e(extra):
    """Browser tests only"""
    run([PYTHON, "scripts/check_browser.py", *extra])
    run([*PYTEST, "-m", "e2e", *extra])


def task_lint(extra):
    """Ruff"""
    run([PYTHON, "-m", "ruff", "check", ".", *extra])


def task_hooks(extra):
    """Turn on the checks that run before every commit (once per copy of the repository)"""
    run([*PRE_COMMIT, "install", *extra])


def task_hooks_run(extra):
    """Run the pre-commit checks on every file now, and scan the whole history for secrets"""
    run([*PRE_COMMIT, "run", "--all-files"])
    run([*PRE_COMMIT, "run", "gitleaks-history", "--hook-stage", "manual", "--all-files"])


def task_audit(extra):
    """Check the locked package versions for known vulnerabilities (pip-audit; needs uv)"""
    uv = shutil.which("uv")
    if uv is None:
        sys.exit("The audit needs uv on this computer: https://docs.astral.sh/uv/")
    with tempfile.TemporaryDirectory() as folder:
        locked = str(Path(folder) / "locked.txt")
        run(
            [uv, "export", "--locked", "--format", "requirements-txt", "--no-emit-project"]
            + ["--quiet", "--output-file", locked]
        )
        run(
            [uv, "tool", "run", PIP_AUDIT, "--requirement", locked, "--require-hashes"]
            + ["--disable-pip"]
        )


def task_backup(extra):
    """Back up both databases (backup_db; SQLite only)"""
    manage("backup_db", *extra)


def task_migrate(extra):
    """Apply migrations to both databases (main and payroll)"""
    manage("migrate")
    manage("migrate", "--database=payroll")


def task_check(extra):
    """Django system check + no forgotten migrations"""
    manage("check")
    manage("makemigrations", "--check", "--dry-run")


def task_reminders_dry_run(extra):
    """Who would get this week's timesheet reminder (sends nothing)"""
    manage("send_timesheet_reminders", "--dry-run", *extra)


def task_reminders(extra):
    """Send this week's timesheet reminder now (once per person per week)"""
    manage("send_timesheet_reminders", *extra)


def task_demo(extra):
    """Build the demo company (seed_demo; refuses when there is data already)"""
    manage("seed_demo", *extra)


def task_secret_key(extra):
    """Print a new random value for DJANGO_SECRET_KEY (prints it once; stores nothing)"""
    print(secrets.token_urlsafe(50))


def task_docker_start(extra):
    """What the Docker web container runs: migrate both databases, then the app on port 8000"""
    task_migrate([])
    os.chdir(ROOT)
    os.execv(PYTHON, [*MANAGE, "runserver", "0.0.0.0:8000", *extra])  # noqa: S606


TASKS = {
    name.removeprefix("task_").replace("_", "-"): function
    for name, function in list(globals().items())
    if name.startswith("task_")
}


def task_help(extra=()):
    """List the tasks"""
    print("Usage: python tasks.py TASK [extra words for the task's command]\n")
    for name, function in TASKS.items():
        print(f"  {name:<18} {function.__doc__}")


TASKS = {"help": task_help, **TASKS}


def main(arguments):
    name, extra = (arguments[0], arguments[1:]) if arguments else ("help", [])
    if name not in TASKS:
        print(f"There is no task {name!r}.\n")
        task_help()
        return 2
    TASKS[name](extra)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
