"""The safety rails around the code (Refactor R4a, D-187): the pre-commit guard against
private files and secrets, the GitHub workflow that needs no secrets and leaks nothing, and the
record of which third-party versions the project ships."""

import importlib.util
import re
import tomllib
from pathlib import Path

import yaml
from django.conf import settings

ROOT = Path(settings.BASE_DIR)
HOOKS = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
WORKFLOW_TEXT = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
WORKFLOW = yaml.safe_load(WORKFLOW_TEXT)


def hook(hook_id):
    return next(h for repo in HOOKS["repos"] for h in repo["hooks"] if h["id"] == hook_id)


def script(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def no_secrets():
    return script("scripts/hooks/no_secrets.py")


def test_pre_commit_blocks_private_files_and_secrets(tmp_path):
    """T-338: the pre-commit guard refuses .env files (not .env.example), SQLite databases and
    anything under backups/, wherever they are; the secrets check flags a secret-sounding name
    given a real-looking value — in .env form or in code — never prints the value, and leaves
    placeholders, template tags, code and the project's known fake values alone; the whole
    repository passes it; Ruff lint and format, merge-conflict, large-file and whitespace
    checks and gitleaks are configured, each third-party hook pinned to an exact commit
    (D-187)."""
    private = hook("private-files")
    assert private["language"] == "fail"  # it can only refuse
    blocked = re.compile(private["files"])
    for path in (".env", ".env.local", "config/.env", "prod.env", "db.sqlite3", "payroll.sqlite3",
                 "db.sqlite3-journal", "old/db-old.sqlite3", "backups/2026-12-08/db.sqlite3",
                 "backups/notes.txt", "employees.csv", "pay-2026-12-10.csv", "imports/real.xlsx",
                 "docs/pay.xls"):  # fmt: skip
        assert blocked.search(path), path
    for path in (".env.example", "docs/runbooks/backup-restore.md", "apps/environment.py",
                 "tests/site/test_env.py", "static/css/theme.css", "data/employees_core.csv",
                 "data/import-templates/pay.csv"):  # fmt: skip
        assert not blocked.search(path), path

    guard = no_secrets()
    made_up = "k3Jx9QmVt7pLz2RwYb8NcHs4Ue6TgAf1"  # no-secrets: allow (this test's own example)
    leak = tmp_path / "settings_local.py"
    leak.write_text(
        f"DJANGO_SECRET_KEY={made_up}\n"  # as in .env
        f'API_TOKEN = "{made_up}"\n'  # as in code
        f'config = {{"db_password": "{made_up}"}}\n'
        'SECRET_KEY = env("DJANGO_SECRET_KEY")\n'  # reads it from the environment: fine
        'password = request.POST.get("password")\n'
        'headers = {"X-CSRFToken": "{{ csrf_token }}"}\n'
        "DJANGO_SECRET_KEY=change-me-to-a-long-random-string\n"  # .env.example's placeholder
        "DEMO_PASSWORD=xxxxxxxxxxxxxxxx\n"
        "PASSWORD_HASHERS = ['django.contrib.auth.hashers.Argon2PasswordHasher']\n"
    )
    assert guard.problems(leak) == [(1, "DJANGO_SECRET_KEY"), (2, "API_TOKEN"), (3, "db_password")]
    assert guard.main([str(leak)]) == 1
    tracked = [p for p in ROOT.rglob("*") if p.is_file() and ".venv" not in p.parts]
    ours = [p.relative_to(ROOT) for p in tracked if p.suffix in {".py", ".md", ".html", ".toml"}]
    ours += [Path(".env.example"), Path("Makefile")]
    assert [(str(p), guard.problems(p)) for p in ours if guard.problems(p)] == []

    ids = [h.get("alias", h["id"]) for repo in HOOKS["repos"] for h in repo["hooks"]]
    for wanted in ("private-files", "no-secrets", "ruff-check", "ruff-format", "detect-private-key",
                   "check-merge-conflict", "check-added-large-files", "trailing-whitespace",
                   "gitleaks", "gitleaks-history"):  # fmt: skip
        assert wanted in ids, wanted
    for repo in HOOKS["repos"]:
        if repo["repo"] != "local":
            assert re.fullmatch(r"[0-9a-f]{40}", repo["rev"]), repo["repo"]
    makefile = (ROOT / "Makefile").read_text()
    assert "hooks:" in makefile and "uv run pre-commit install" in makefile
    ignored = (ROOT / ".gitignore").read_text()
    assert all(line in ignored for line in (".env\n", "*.sqlite3\n", "backups/\n"))


def test_ci_needs_no_secrets_and_leaks_nothing():
    """T-339: the GitHub workflow runs on every push and pull request with read-only
    permission; it uses no stored secret, makes a random Django secret key for the run and
    masks it, never prints the environment, writes no .env, seeds no demo data and uploads no
    artifact; it installs the locked packages, runs the pre-commit checks, the secrets scan of
    the history and scripts/test_all.sh (lint, checks, tests with coverage, browser tests),
    and a separate vulnerability check that also runs weekly; every action is pinned to an
    exact commit (D-187). The tests run once, on a throwaway PostgreSQL in "C" order — the only
    database since Change 17 — made by the Docker script with an owner and an app login for
    each database, the app logins being what the app runs with, and PostgreSQL 18's own tools
    for the restore rehearsal; a second job builds both Docker images, checks the compose file
    with the example settings and checks the app image for private files and a non-root user;
    nothing is pushed (D-188, D-189, D-206, D-208)."""
    triggers = WORKFLOW[True]  # YAML reads the key "on" as true
    assert {"push", "pull_request", "schedule"} <= set(triggers)
    assert "pull_request_target" not in WORKFLOW_TEXT  # never runs a stranger's code with access
    assert WORKFLOW["permissions"] == {"contents": "read"}
    for job in WORKFLOW["jobs"].values():
        assert "permissions" not in job  # no job widens it

    assert not re.search(r"\$\{\{\s*(secrets|env)\b", WORKFLOW_TEXT)  # no stored secret is read
    for forbidden in ("upload-artifact", "printenv", "set -x", "seed_demo", "DEMO_PASSWORD",
                      "cat .env", "> .env", "migrate"):  # fmt: skip
        assert forbidden not in WORKFLOW_TEXT, forbidden
    steps = [step for job in WORKFLOW["jobs"].values() for step in job["steps"]]
    runs = "\n".join(step.get("run", "") for step in steps)
    assert "secrets.token_urlsafe(64)" in runs and "::add-mask::$key" in runs
    assert runs.index("::add-mask::") < runs.index("DJANGO_SECRET_KEY=$key")
    for command in ("uv sync --locked", "uv run pre-commit run --all-files",
                    "pre-commit run gitleaks-history", "playwright install --with-deps chromium",
                    "bash scripts/test_all.sh", "bash scripts/audit.sh"):  # fmt: skip
        assert command in runs, command
    used = [step["uses"] for step in steps if "uses" in step]
    assert used and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", use) for use in used), used
    assert all(s.get("with", {}).get("persist-credentials") is False for s in steps
               if s.get("uses", "").startswith("actions/checkout"))  # fmt: skip
    assert WORKFLOW["jobs"]["tests"]["if"] == "github.event_name != 'schedule'"

    # PostgreSQL only (Change 17), and the Docker images build.
    tests = WORKFLOW["jobs"]["tests"]
    assert "strategy" not in tests and "sqlite" not in WORKFLOW_TEXT.lower()
    postgres = tests["services"]["postgres"]
    assert re.fullmatch(r"postgres:18-alpine@sha256:[0-9a-f]{64}", postgres["image"])
    assert postgres["env"]["POSTGRES_INITDB_ARGS"] == "--locale=C --encoding=UTF8"  # D-188
    throwaway = postgres["env"]["POSTGRES_PASSWORD"]  # written in the file: it protects nothing
    use_postgres = next(s for s in tests["steps"] if "10-create-databases.sql" in s.get("run", ""))
    run, own = use_postgres["run"], use_postgres["env"]
    assert own["PGPASSWORD"] == throwaway
    assert "--username postgres" in run
    for prefix, name, database in (
        ("", "MAIN", "timesheet"),
        ("PAYROLL_", "PAYROLL", "timesheet_payroll"),
    ):  # an owner and an app login for each database (D-205, D-208)
        app = f"{own[f'{name}_DB_USER']}:{own[f'{name}_DB_PASSWORD']}"
        owner = f"{own[f'{name}_DB_OWNER']}:{own[f'{name}_DB_OWNER_PASSWORD']}"
        assert f'"{prefix}DATABASE_URL=postgres://{app}@localhost:5432/{database}"' in run
        assert f'"{prefix}DATABASE_OWNER_URL=postgres://{owner}@localhost:5432/{database}"' in run
    logins = [
        own[f"{name}_DB_{kind}"] for name in ("MAIN", "PAYROLL") for kind in ("USER", "OWNER")
    ]
    assert len(set(logins)) == 4
    tools = next(s for s in tests["steps"] if "postgresql-client-18" in s.get("run", ""))
    assert tests["steps"].index(tools) < next(
        i for i, s in enumerate(tests["steps"]) if s.get("run") == "bash scripts/test_all.sh"
    )
    assert tests["steps"].index(use_postgres) < next(
        i for i, s in enumerate(tests["steps"]) if s.get("run") == "bash scripts/test_all.sh"
    )
    docker = WORKFLOW["jobs"]["docker"]
    assert docker["if"] == "github.event_name != 'schedule'"
    built = "\n".join(step.get("run", "") for step in docker["steps"])
    for command in ("TIMESHEET_ENV_FILE=docker.env.example docker compose config --quiet",
                    "docker build --target app", "docker build --target test",
                    "python scripts/check_image.py", 'id -u)" != "0"'):  # fmt: skip
        assert command in built, command
    assert "docker push" not in WORKFLOW_TEXT and "docker login" not in WORKFLOW_TEXT

    audit = (ROOT / "scripts" / "audit.sh").read_text()
    assert "uv export --locked" in audit and "pip-audit" in audit and "--require-hashes" in audit
    test_all = (ROOT / "scripts" / "test_all.sh").read_text()
    assert "--cov" in test_all and "pytest -m e2e" in test_all  # CI runs the very same script
    readme = (ROOT / "README.md").read_text()
    assert "actions/workflows/ci.yml/badge.svg" in readme


def test_recorded_versions_match_what_is_shipped():
    """T-340: the project stays on Django 5.2 LTS and Python 3.13, with every Python package
    locked in uv.lock; static/vendor/README.md names the version that each vendored
    front-end file really is (D-187)."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "django>=5.2,<5.3" in project["project"]["dependencies"]
    assert project["project"]["requires-python"] == ">=3.13"
    assert (ROOT / ".python-version").read_text().strip() == "3.13"
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    locked = {package["name"]: package["version"] for package in lock["package"]}
    assert locked["django"].startswith("5.2.")
    for name in ("django-axes", "argon2-cffi", "django-environ", "openpyxl", "pytest", "ruff",
                 "playwright", "pre-commit"):  # fmt: skip
        assert name in locked, name

    vendor = ROOT / "static" / "vendor"
    table = (vendor / "README.md").read_text()
    recorded = dict(re.findall(r"^\| ([A-Za-z.]+)[^|]*\| ([\d.]+) \|", table, re.M))
    shipped = {
        "Bootstrap": re.search(
            r"Bootstrap\s+v([\d.]+)", (vendor / "bootstrap/bootstrap.min.css").read_text()[:300]
        ),
        "HTMX": re.search(r'version:"([\d.]+)"', (vendor / "htmx/htmx.min.js").read_text()),
        "Chart.js": re.search(
            r"Chart\.js v([\d.]+)", (vendor / "chartjs/chart.umd.min.js").read_text()[:200]
        ),
        "Lucide": re.search(
            r"Lucide icons v([\d.]+)", (vendor / "lucide/sprite.svg").read_text()[:200]
        ),
    }
    for library, found in shipped.items():
        assert found and recorded[library] == found.group(1), library
    script = (vendor / "bootstrap/bootstrap.bundle.min.js").read_text()[:300]
    assert f"Bootstrap v{recorded['Bootstrap']}" in script


def test_missing_test_browser_is_one_clear_line(capsys):
    """T-341: scripts/test_all.sh and `make e2e` check for the browser tests' browser before
    anything else; when it is missing (never downloaded, or Playwright was updated) the check
    fails with one line naming the command to run, and when a --browser-channel browser is
    missing it says that instead; a browser that starts passes (D-187)."""
    check = script("scripts/check_browser.py")

    def missing(channel):
        raise RuntimeError(
            "BrowserType.launch: Executable doesn't exist at /somewhere/chrome-headless-shell\n"
            "Looks like Playwright was just installed or updated.\n"
            "Please run the following command: playwright install"
        )

    asked = []
    assert check.problem([], start=asked.append) == "" and asked == [None]
    assert check.problem(["--browser-channel", "chrome"], start=asked.append) == ""
    assert check.problem(["-x", "--browser-channel=msedge"], start=asked.append) == ""
    assert asked == [None, "chrome", "msedge"]  # it starts the browser the tests will use

    line = check.problem([], start=missing)
    assert line == check.MISSING and "uv run playwright install chromium" in line
    assert "\n" not in line and "/somewhere" not in line
    assert "--browser-channel (chrome)" in check.problem(["--browser-channel", "chrome"], missing)

    def broken(channel):
        raise RuntimeError("Target closed\nlong call log")

    assert check.problem([], start=broken) == "The test browser could not start: Target closed"
    check.start_and_close = missing
    assert check.main([]) == 1
    assert check.MISSING in capsys.readouterr().err

    test_all = (ROOT / "scripts" / "test_all.sh").read_text()
    first = 'uv run python scripts/check_browser.py "$@"'
    assert first in test_all and test_all.index(first) < test_all.index("uv run ruff check")
    makefile = (ROOT / "Makefile").read_text()
    assert "\ne2e:  ## Browser tests only\n\tuv run python tasks.py e2e\n" in makefile
    tasks = (ROOT / "tasks.py").read_text()
    e2e = tasks[tasks.index("def task_e2e(") :]
    assert e2e.index("scripts/check_browser.py") < e2e.index('"-m", "e2e"')


def test_browser_tests_wait_for_the_message_of_their_own_action():
    """T-342: in the browser tests, every wait for a message (toast) after a click first takes
    the messages already on the page away (helpers.forget_toasts), so an earlier "Draft
    saved.", which stays for 6 seconds, can never confirm a later save while that save is
    still running — the cause of "database table is locked" in T-243."""
    wait = re.compile(r'^\s+expect\((\w+)\.get_by_role\("alert"\)\)\.to_(have|contain)_text\(')
    checked = 0
    for file in sorted((ROOT / "tests" / "e2e").glob("test_*.py")):
        lines = file.read_text().splitlines()
        for number, line in enumerate(lines):
            found = wait.match(line)
            if not found or found.group(1) == "panel":  # a dialog's own inline message
                continue
            where = f"{file.name}:{number + 1}"
            assert ".click()" in lines[number - 1], where
            assert lines[number - 2].strip() == f"forget_toasts({found.group(1)})", where
            checked += 1
    assert checked >= 23
    helpers = (ROOT / "tests" / "e2e" / "helpers.py").read_text()
    assert "def forget_toasts(page):" in helpers
