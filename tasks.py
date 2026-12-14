"""The everyday commands, for any computer (Refactor R4b, D-190).

The same tasks as the Makefile, written in Python so they need no `make`, no bash and no Unix
tools: Windows, macOS and Linux alike, and inside the Docker containers.

    uv run python tasks.py              # lists the tasks
    uv run python tasks.py test         # the same as `make test`
    docker compose exec web python tasks.py demo      # inside Docker

Each task only runs what it says; none deletes or reseeds data (`restore` replaces both
databases with a backup, after asking). Extra words go to the task's last command, e.g.
`python tasks.py test --browser-channel chrome`. Standard library only, and every command is run
with the Python that runs this file — so it works the same in the project's own environment
(`uv run`) and in a container.

The app needs two PostgreSQL databases (D-206). With no database address set (your own
computer), the tasks that need them start the Docker `db` container first (`database`); inside
Docker, on GitHub and on a server an address is set and nothing is started. Migrations and
backups run as the databases' owners, everything else as the app logins (D-208).
"""

import importlib.util
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
MANAGE = [PYTHON, "manage.py"]
PYTEST = [PYTHON, "-m", "pytest"]
PRE_COMMIT = [PYTHON, "-m", "pre_commit"]

# `test`: the steps of scripts/test_all.sh, in its order (T-354 keeps the two the same). The
# words after "uv run" in that script are the words after the Python here.
TEST_STEPS = (
    ("PostgreSQL (started in Docker when no address is set)", ["tasks.py", "database"]),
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
BROWSER_STEPS = (1, 6)  # the steps that get the extra words (e.g. --browser-channel chrome)

PIP_AUDIT = "pip-audit==2.10.1"  # the same version as scripts/audit.sh
WAIT_SECONDS = 120  # how long a task waits for the web container's start-up (D-214)
STILL_STARTING = (
    "The app is still starting (its database is being prepared): try again in a moment. "
    "`docker compose logs web` shows how far it is."
)


def run(command, **options):
    """Run one command in the project folder; stop the task if it fails. Never through a shell,
    so it behaves the same on every system."""
    print("$", " ".join(str(part) for part in command), flush=True)
    done = subprocess.run(command, cwd=ROOT, check=False, **options)  # noqa: S603
    if done.returncode:
        sys.exit(done.returncode)


def manage(*words, owner=False):
    """A Django command; as the databases' owners when `owner` (migrations, backups)."""
    environment = {**os.environ, "TIMESHEET_DB_LOGIN": "owner"} if owner else None
    run([*MANAGE, *words], env=environment)


def database_address_set():
    """True when DATABASE_URL is set, in the environment or in .env: then the databases are
    somewhere else (Docker's web and tests containers, GitHub, a server) and nothing starts."""
    if os.environ.get("DATABASE_URL"):
        return True
    env = ROOT / ".env"
    lines = env.read_text(encoding="utf-8").splitlines() if env.is_file() else []
    return any(line.strip().startswith("DATABASE_URL=") for line in lines)


def docker_compose(*words, check=True):
    docker = shutil.which("docker")
    if docker is None:
        sys.exit(
            "The app needs PostgreSQL, which these tasks start in Docker: install Docker "
            "(README, Before you start), or set DATABASE_URL and PAYROLL_DATABASE_URL in .env."
        )
    command = [docker, "compose", *words]
    if check:
        return run(command)
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603


def web_is_running():
    answer = docker_compose("ps", "--status", "running", "--quiet", "web", check=False)
    return answer.returncode == 0 and bool(answer.stdout.strip())


def needs(tool, task):
    """Stop with one clear line when a task's tool is not installed here (D-196): the Docker
    `web` container holds the app only; the test tools are in the `tests` container."""
    if importlib.util.find_spec(tool) is not None:
        return
    if task.startswith("hooks"):  # they need the Git folder, which no container has
        sys.exit(
            f"{tool} is not installed here. Run it outside Docker: uv run python tasks.py {task}"
        )
    sys.exit(
        f"This container (or environment) has no test tools: {tool} is not installed.\n"
        f"In Docker run:  docker compose run --rm tests python tasks.py {task}\n"
        "Without Docker:  uv sync   (installs them), then run the task again."
    )


def example_values():
    """{name: example value} of the two lines everyone must change, read from the example
    settings files that are in the project folder (never the private ones)."""
    found = {}
    for name in ("docker.env.example", ".env.example"):
        file = ROOT / name
        if file.is_file():
            for line in file.read_text(encoding="utf-8").splitlines():
                key, _, value = line.partition("=")
                if key in ("DJANGO_SECRET_KEY", "DEMO_PASSWORD"):
                    found.setdefault(key, value.strip())
    return found


def unchanged_settings():
    """The names among DJANGO_SECRET_KEY / DEMO_PASSWORD that still hold their example value."""
    return [name for name, value in example_values().items() if os.environ.get(name) == value]


def tables_ready(task):
    """The database's tables exist before a task uses them (D-214). On your own computer the
    tasks migrate first; in Docker the web container migrates as it starts, so the task waits
    for it (up to two minutes) instead of failing with a traceback."""
    if not database_address_set():
        task_migrate([])  # starts the database first
        return
    checks = (
        [*MANAGE, "migrate", "--check"],
        [*MANAGE, "migrate", "--check", "--database=payroll"],
    )
    for waited in range(0, WAIT_SECONDS, 2):
        if all(
            subprocess.run(c, cwd=ROOT, capture_output=True, check=False).returncode == 0  # noqa: S603
            for c in checks
        ):
            return
        if waited == 0:
            print(f"The app is still starting; {task} waits until it is ready …", flush=True)
        time.sleep(2)
    sys.exit(STILL_STARTING)


def task_database(extra):
    """Start PostgreSQL in Docker for this computer (only when no database address is set)"""
    if database_address_set():
        print("DATABASE_URL is set: the databases are there, nothing to start.", flush=True)
        return
    settings_file = Path(os.environ.get("TIMESHEET_ENV_FILE", "docker.env"))
    if not (settings_file if settings_file.is_absolute() else ROOT / settings_file).is_file():
        sys.exit(
            f"{settings_file} is missing: cp docker.env.example docker.env, then change its two "
            "lines (README, quick start)."
        )
    docker_compose("up", "--detach", "--wait", "db")


def task_run(extra):
    """Start PostgreSQL if needed, migrate, then the app on http://127.0.0.1:8000"""
    task_database([])
    task_migrate([])
    manage("runserver", *extra)


def task_test(extra):
    """Everything: database, lint, checks, tests with coverage, browser tests (test_all.sh)"""
    needs("pytest", "test")
    for number, (title, words) in enumerate(TEST_STEPS):
        print(f"==> {title}", flush=True)
        run([PYTHON, *words, *(extra if number in BROWSER_STEPS else [])])
    print("\nAll checks passed.")


def task_test_fast(extra):
    """Unit + integration tests (no browser)"""
    needs("pytest", "test-fast")
    task_database([])
    run([*PYTEST, "-m", "not e2e", *extra])


def task_e2e(extra):
    """Browser tests only"""
    needs("pytest", "e2e")
    task_database([])
    run([PYTHON, "scripts/check_browser.py", *extra])
    run([*PYTEST, "-m", "e2e", *extra])


def task_lint(extra):
    """Ruff"""
    needs("ruff", "lint")
    run([PYTHON, "-m", "ruff", "check", ".", *extra])


def task_hooks(extra):
    """Turn on the checks that run before every commit (once per copy of the repository)"""
    needs("pre_commit", "hooks")
    run([*PRE_COMMIT, "install", *extra])


def task_hooks_run(extra):
    """Run the pre-commit checks on every file now, and scan the whole history for secrets"""
    needs("pre_commit", "hooks-run")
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
    """Back up both databases together into backups/postgres/ (they hold pay: keep them safe)"""
    task_database([])
    manage("backup_databases", *extra, owner=True)


def task_restore(extra):
    """Restore both databases from one backup folder: python tasks.py restore FOLDER"""
    if not extra:
        sys.exit("Name the backup folder: python tasks.py restore backups/postgres/<date-time>")
    task_database([])
    stopped = not database_address_set() and web_is_running()
    if stopped:  # the app must not be connected while its databases are replaced
        docker_compose("stop", "web")
    try:
        manage("restore_databases", *extra, owner=True)
    finally:
        if stopped:
            docker_compose("start", "web")


def task_migrate(extra):
    """Apply migrations to both databases (main and payroll), as their owners"""
    task_database([])
    manage("migrate", owner=True)
    manage("migrate", "--database=payroll", owner=True)


def task_check(extra):
    """Django system check + no forgotten migrations"""
    manage("check")
    manage("makemigrations", "--check", "--dry-run")


def task_reminders_dry_run(extra):
    """Who would get this week's timesheet reminder (sends nothing)"""
    tables_ready("reminders-dry-run")
    manage("send_timesheet_reminders", "--dry-run", *extra)


def task_reminders(extra):
    """Send this week's timesheet reminder now (once per person per week)"""
    tables_ready("reminders")
    manage("send_timesheet_reminders", *extra)


def task_demo(extra):
    """Build the demo company (seed_demo; refuses when there is data already)"""
    tables_ready("demo")
    manage("seed_demo", *extra)


def task_secret_key(extra):
    """Print a new random value for DJANGO_SECRET_KEY (prints it once; stores nothing)"""
    print(secrets.token_urlsafe(50))


def task_docker_start(extra):
    """What the Docker web container runs: migrate both databases, then the app on port 8000"""
    unchanged = unchanged_settings()
    if unchanged:  # the first line of `docker compose logs web` says what to do (D-196)
        print(
            f"docker.env still has the example value of {' and '.join(unchanged)}. Open "
            "docker.env, change it (README, quick start), then run: docker compose up -d",
            flush=True,
        )
    if "DJANGO_SECRET_KEY" in unchanged:
        sys.exit(1)  # the app would refuse to start anyway (directory.E001)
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
