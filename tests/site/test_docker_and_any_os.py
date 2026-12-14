"""Docker for local development and "runs on any operating system" (Refactor R4b, D-189,
D-190): the image and compose files hold nothing private, the example settings are safe, every
make task has a twin that needs no make or shell, and the handover names what is not done."""

import ast
import importlib.util
import os
import re
import shlex
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from django.conf import settings

from apps.directory.checks import EXAMPLE_SECRET_KEY, secret_key_problem
from apps.directory.management.commands.seed_demo import EXAMPLE_DEMO_PASSWORD
from apps.notifications.services.safety import transport_problem

ROOT = Path(settings.BASE_DIR)
COMPOSE_TEXT = (ROOT / "compose.yaml").read_text()
COMPOSE = yaml.safe_load(COMPOSE_TEXT)
DOCKERFILE = (ROOT / "Dockerfile").read_text()
PINNED = re.compile(r"@sha256:[0-9a-f]{64}$")


def script(path):
    spec = importlib.util.spec_from_file_location(Path(path).stem, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def env_file(name):
    lines = (ROOT / name).read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


def test_docker_files_hold_nothing_private(tmp_path, settings):
    """T-353: the Dockerfile installs the locked packages, runs as an ordinary user and pins its
    base images; .dockerignore keeps .env files, databases, backups and Git history out of an
    image (scripts/check_image.py finds them if one gets in); compose.yaml starts the app,
    PostgreSQL (health check, named volume, "C" order, its port published to this computer
    only, for make run and make test, D-206) and Mailpit on the app's own network, publishes
    ports to this computer only and holds no password; the
    example settings are marked local development only, use the placeholders the app refuses,
    a database password registered as fake, and mail to localhost only; docker.env itself can
    never be committed (D-189)."""
    sources = re.findall(r"^(?:FROM|COPY --from=)\s*(\S+)", DOCKERFILE, re.M)
    images = [source for source in sources if source != "base"]
    assert len(images) == 2 and all(PINNED.search(image) for image in images), images
    assert images[0].startswith("python:3.13-slim@")
    assert DOCKERFILE.count("uv sync --locked") == 2 and "--no-dev" in DOCKERFILE
    for stage in DOCKERFILE.split("\nFROM base AS ")[1:]:
        assert stage.rindex("\nUSER app\n") < stage.rindex("\nCMD ")  # not root when it runs
    assert not re.search(r"(?i)^(ENV|ARG).*(password|secret|token)", DOCKERFILE, re.M)
    assert "docker.env" not in DOCKERFILE and "COPY .env" not in DOCKERFILE

    ignored = (ROOT / ".dockerignore").read_text().splitlines()
    for line in (".env", ".env.*", "!.env.example", "docker.env", "*.sqlite3", "backups/", ".git/"):
        assert line in ignored, line
    check_image = script("scripts/check_image.py")
    (tmp_path / ".env.example").write_text("")
    (tmp_path / "manage.py").write_text("")
    assert check_image.private_files(tmp_path) == []
    for name in (".env", "docker.env", "db.sqlite3", "db.sqlite3-journal"):
        (tmp_path / name).write_text("")
    (tmp_path / "backups").mkdir()
    assert check_image.private_files(tmp_path) == [
        ".env", "backups", "db.sqlite3", "db.sqlite3-journal", "docker.env"
    ]  # fmt: skip

    services = COMPOSE["services"]
    assert set(services) == {"web", "db", "mailpit", "tests"} and COMPOSE["name"] == "timesheet"
    for name in ("web", "db", "tests"):
        assert services[name]["env_file"] == "${TIMESHEET_ENV_FILE:-docker.env}", name
    written = [key for service in services.values() for key in service.get("environment", {})]
    assert written == ["POSTGRES_INITDB_ARGS"]  # every other setting comes from docker.env
    assert "POSTGRES_PASSWORD" not in COMPOSE_TEXT  # only in docker.env
    web, db, mailpit = services["web"], services["db"], services["mailpit"]
    assert web["build"]["target"] == "app" and services["tests"]["build"]["target"] == "test"
    assert web["depends_on"]["db"]["condition"] == "service_healthy"
    assert web["ports"] and all(port.startswith("127.0.0.1:") for port in web["ports"])
    assert PINNED.search(db["image"]) and db["image"].startswith("postgres:18")
    assert "pg_isready" in " ".join(db["healthcheck"]["test"])
    assert db["ports"] == ["127.0.0.1:${TIMESHEET_DB_PORT:-5433}:5432"]  # this computer only
    assert db["environment"]["POSTGRES_INITDB_ARGS"] == "--locale=C --encoding=UTF8"
    assert "pgdata:/var/lib/postgresql" in db["volumes"] and "pgdata" in COMPOSE["volumes"]
    init = (ROOT / "docker/postgres/10-create-databases.sql").read_text()
    assert "CREATE DATABASE timesheet_payroll OWNER" in init  # more: T-418
    assert PINNED.search(mailpit["image"]) and mailpit["image"].startswith("axllent/mailpit@")
    assert mailpit["network_mode"] == "service:web" and "ports" not in mailpit  # mail = localhost
    assert services["tests"]["profiles"] == ["tools"]  # never started by `up`

    text = (ROOT / "docker.env.example").read_text()
    assert "LOCAL DEVELOPMENT ONLY" in text and "Never use it" in text
    example = env_file("docker.env.example")
    guard = script("scripts/hooks/no_secrets.py")
    assert example["POSTGRES_PASSWORD"] in guard.ALLOWED_VALUES
    assert guard.problems(ROOT / "docker.env.example") == []
    assert guard.problems(ROOT / "compose.yaml") == [] and guard.problems(ROOT / "Dockerfile") == []
    for name, database in (("MAIN", "timesheet"), ("PAYROLL", "timesheet_payroll")):
        prefix = "" if name == "MAIN" else "PAYROLL_"
        for kind, address in (("USER", "DATABASE_URL"), ("OWNER", "DATABASE_OWNER_URL")):
            user = example[f"{name}_DB_{kind}"]
            password = example[
                f"{name}_DB_PASSWORD" if kind == "USER" else f"{name}_DB_OWNER_PASSWORD"
            ]
            assert password in guard.ALLOWED_VALUES
            expected = f"postgres://{user}:{password}@db:5432/{database}"
            assert example[prefix + address] == expected
    assert example["DJANGO_SECRET_KEY"] == EXAMPLE_SECRET_KEY  # refused by the app (D-145)
    assert secret_key_problem(example["DJANGO_SECRET_KEY"])
    assert example["DEMO_PASSWORD"] == EXAMPLE_DEMO_PASSWORD  # refused by seed_demo (D-146)
    assert (example["DJANGO_DEBUG"], example["EMAIL_ALLOW_EXTERNAL"]) == ("False", "False")
    settings.EMAIL_LOCAL_ONLY, settings.EMAIL_ALLOW_EXTERNAL = True, False
    settings.EMAIL_BACKEND, settings.EMAIL_HOST = example["EMAIL_BACKEND"], example["EMAIL_HOST"]
    assert example["EMAIL_HOST"] == "localhost" and transport_problem() is None
    settings.EMAIL_HOST = "mailpit"  # the usual Docker way is refused by the mail rule (D-175)
    assert transport_problem()

    hooks = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    private = next(
        h for repo in hooks["repos"] for h in repo["hooks"] if h["id"] == "private-files"
    )
    blocked = re.compile(private["files"])
    assert blocked.search("docker.env") and not blocked.search("docker.env.example")
    assert "docker.env\n" in (ROOT / ".gitignore").read_text()


def test_every_make_task_works_without_make_or_a_shell(monkeypatch, capsys):
    """T-354: tasks.py offers every Makefile task under the same name (plus secret-key and
    docker-start), with the standard library only and never through a shell; `test` runs the
    steps of scripts/test_all.sh in the same order, starting with the database; migrate does
    both databases as their owners; an unknown task lists the tasks and fails (D-190, D-208)."""
    tasks = script("tasks.py")
    makefile = (ROOT / "Makefile").read_text()
    make_tasks = set(re.findall(r"^([a-z0-9-]+):", makefile, re.M))
    assert make_tasks and make_tasks <= set(tasks.TASKS), make_tasks - set(tasks.TASKS)
    assert {"demo", "restore", "database", "secret-key", "docker-start", "help"} <= set(tasks.TASKS)
    assert all(function.__doc__ for function in tasks.TASKS.values())

    source = (ROOT / "tasks.py").read_text()
    imported = {
        (node.module if isinstance(node, ast.ImportFrom) else alias.name).split(".")[0]
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import | ast.ImportFrom)
        for alias in node.names
    }
    assert imported <= sys.stdlib_module_names, imported - sys.stdlib_module_names
    assert "shell=True" not in source and "os.system" not in source and '"bash"' not in source

    def as_words(step):  # ["-m", "ruff", …] → ruff …; ["manage.py", …] → python manage.py …
        return step[1:] if step[0] == "-m" else ["python", *step]

    script_steps = [
        shlex.split(line.removeprefix("uv run ").replace('"$@"', ""))
        for line in (ROOT / "scripts/test_all.sh").read_text().splitlines()
        if line.startswith("uv run ")
    ]
    assert [as_words(words) for _, words in tasks.TEST_STEPS] == script_steps
    assert len(script_steps) == 7 and script_steps[0] == ["python", "tasks.py", "database"]

    ran, logins = [], []
    monkeypatch.setattr(tasks, "database_address_set", lambda: True)  # nothing to start here

    def remember(command, **options):
        ran.append(command[1:])
        logins.append((options.get("env") or {}).get("TIMESHEET_DB_LOGIN"))

    monkeypatch.setattr(tasks, "run", remember)
    assert tasks.main(["migrate"]) == 0
    assert ran == [["manage.py", "migrate"], ["manage.py", "migrate", "--database=payroll"]]
    assert logins == ["owner", "owner"]  # migrations are the owners' (D-208)
    ran.clear()
    assert tasks.main(["test", "--browser-channel", "chrome"]) == 0
    assert ran[0] == ["tasks.py", "database"]
    assert ran[1] == ["scripts/check_browser.py", "--browser-channel", "chrome"]  # checked early
    assert ran[2] == ["-m", "ruff", "check", "."] and ran[-1][-2:] == [
        "--browser-channel",
        "chrome",
    ]
    assert "All checks passed." in capsys.readouterr().out
    assert tasks.main(["no-such-task"]) == 2 and "There is no task" in capsys.readouterr().out
    assert tasks.main([]) == 0 and "reminders-dry-run" in capsys.readouterr().out
    assert tasks.main(["secret-key"]) == 0 and len(capsys.readouterr().out.strip()) >= 50


def test_nothing_in_the_main_path_needs_one_operating_system():
    """T-355: Git checks every text file out with Unix line endings on every system
    (.gitattributes) and no project file has Windows ones; the app, the settings, the task
    runner and the Docker files name no folder of one person's computer and call no
    macOS-only tool; the bash scripts say so in their first line (D-190)."""
    attributes = (ROOT / ".gitattributes").read_text().splitlines()
    assert "* text=auto eol=lf" in attributes
    for kind in ("*.png binary", "*.woff2 binary", "*.sqlite3 binary"):
        assert kind in attributes, kind

    skipped = {
        ".venv",
        ".git",
        "node_modules",
        "htmlcov",
        "backups",
        ".pytest_cache",
        ".ruff_cache",
    }
    kinds = {".py", ".html", ".txt", ".md", ".sh", ".yaml", ".yml", ".toml", ".css", ".js", ".sql"}
    names = {"Dockerfile", "Makefile", ".gitattributes", ".dockerignore", "docker.env.example"}
    checked = 0
    for path in ROOT.rglob("*"):
        if skipped & set(path.relative_to(ROOT).parts) or not path.is_file():
            continue
        if path.suffix in kinds or path.name in names:
            assert b"\r\n" not in path.read_bytes(), path
            checked += 1
    assert checked > 300

    main_path = [ROOT / "tasks.py", ROOT / "manage.py", ROOT / "compose.yaml", ROOT / "Dockerfile"]
    main_path += [p for folder in ("apps", "config") for p in (ROOT / folder).rglob("*.py")]
    main_path += [ROOT / "scripts/check_browser.py", ROOT / "scripts/check_image.py"]
    mac_only = re.compile(
        r"/Users/|~/Documents|\$HOME|launchctl|\bbrew |\bopen -[ae]\b|pbcopy|sw_vers"
    )
    for path in main_path:
        assert not mac_only.search(path.read_text()), path
    for name in ("test_all.sh", "audit.sh", "doctor.sh"):
        assert (ROOT / "scripts" / name).read_text().startswith("#!/usr/bin/env bash\n"), name


def test_handover_says_how_to_start_and_what_is_not_done():
    """T-356: docs/handover.md says what the app does, how to start and test it, where the rules
    live, what the tests cover and — under "NOT DONE — your decision" — the eight things left
    to the team; the README has one quick start (Docker, D-206) with the one command each for start,
    demo data, tests, stop and reset, and the one reminder command any scheduler can call,
    with launchd as an optional Mac example (D-189, D-190)."""
    handover = (ROOT / "docs/handover.md").read_text()
    for heading in ("## What the app does", "## Start it", "## Test it", "## Where the rules live",
                    "## NOT DONE — your decision"):  # fmt: skip
        assert f"\n{heading}\n" in handover, heading
    not_done = handover.split("## NOT DONE — your decision")[1].split("\n## ")[0]
    for item in ("Production web server and settings", "Scheduler and background work",
                 "Company login / single sign-on", "Real email", "Backups",
                 "Monitoring and logs", "Cloud hosting", "Moving real data"):  # fmt: skip
        assert f"**{item}.**" in not_done, item
    assert len(re.findall(r"^\d+\. \*\*", not_done, re.M)) == 8
    for path in re.findall(r"`((?:apps|config|static|templates)/[\w/.]+\.(?:py|css))`", handover):
        assert (ROOT / path).exists(), path

    readme = (ROOT / "README.md").read_text()
    for heading in (
        "## Before you start",
        "## Quick start",
        "### Windows notes",
        "### Working on the code",
    ):  # fmt: skip — one quick start (D-206)
        assert f"\n{heading}\n" in readme, heading
    assert "sqlite" not in readme.lower()
    for command in ("docker compose up -d --build", "docker compose exec web python tasks.py demo",
                    "docker compose run --rm tests", "docker compose down",
                    "docker compose down --volumes"):  # fmt: skip
        assert command in readme and command in (ROOT / "docs/runbooks/docker.md").read_text()
        assert command in COMPOSE_TEXT or command == "docker compose down"
    assert "python manage.py send_timesheet_reminders --scheduled" in readme
    for scheduler in ("cron", "Windows Task Scheduler", "cloud scheduler"):
        assert scheduler in readme, scheduler
    assert "Optional example for one Mac (launchd)" in readme
    assert "docs/handover.md" in readme


def test_the_first_day_in_docker_says_what_to_do(monkeypatch, capsys):
    """T-374: where the test tools are not installed (the Docker web container) the tasks that
    need them stop with one line naming the tests container; docker-start names an unchanged
    example value of docker.env in its first line and stops for the secret key; the Docker
    example settings and the docs give one address, http://127.0.0.1:8000 (D-196)."""
    tasks = script("tasks.py")
    ran = []
    monkeypatch.setattr(tasks, "run", lambda command, **options: ran.append(command))
    monkeypatch.setattr(tasks.importlib.util, "find_spec", lambda name: None)
    for name in ("lint", "test", "test-fast", "e2e"):
        with pytest.raises(SystemExit) as stopped:
            tasks.TASKS[name]([])
        assert f"docker compose run --rm tests python tasks.py {name}" in str(stopped.value)
    for name in ("hooks", "hooks-run"):
        with pytest.raises(SystemExit, match="outside Docker"):
            tasks.TASKS[name]([])
    assert ran == []  # nothing was started
    monkeypatch.setattr(tasks, "database_address_set", lambda: True)  # as in the container
    # The databases are ready (D-214, T-442): never ask a real one from a test.
    ready = SimpleNamespace(returncode=0)
    monkeypatch.setattr(tasks.subprocess, "run", lambda command, **options: ready)
    for name in ("check", "migrate", "reminders-dry-run"):  # these need no test tool
        tasks.TASKS[name]([])
    assert ran

    example = tasks.example_values()
    assert set(example) == {"DJANGO_SECRET_KEY", "DEMO_PASSWORD"}
    monkeypatch.setenv("DJANGO_SECRET_KEY", example["DJANGO_SECRET_KEY"])
    monkeypatch.setenv("DEMO_PASSWORD", "a-password-of-my-own")
    ran.clear()
    capsys.readouterr()
    with pytest.raises(SystemExit):
        tasks.TASKS["docker-start"]([])
    first_line = capsys.readouterr().out.splitlines()[0]
    assert first_line.startswith("docker.env still has the example value of DJANGO_SECRET_KEY.")
    assert "docker compose up -d" in first_line and ran == []
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x" * 60)
    assert tasks.unchanged_settings() == []

    settings_file = (ROOT / "docker.env.example").read_text()
    assert "SITE_URL=http://127.0.0.1:8000" in settings_file and "localhost:80" not in settings_file
    for name in ("README.md", "docs/handover.md", "docs/runbooks/docker.md"):
        text = (ROOT / name).read_text()
        assert "http://localhost:8000" not in text, name
        assert "docker compose run --rm tests python tasks.py" in text, name
    handover = (ROOT / "docs/handover.md").read_text()
    assert "## Tell the team on day one" in handover and "## Before real data" in handover
    assert "\n13. " in handover.split("## Before real data")[1].split("\n## ")[0]


def test_the_tasks_start_postgresql_only_where_no_address_is_set(monkeypatch, tmp_path, capsys):
    """T-429: with no database address (your own computer) `database` starts the Docker `db`
    container and waits until it is ready, and run, test-fast, e2e, migrate, demo, backup and
    restore call it first; with DATABASE_URL set in the environment or in .env (the Docker
    containers, GitHub, a server) nothing is started; without docker.env it says what to do;
    `restore` without a folder refuses, and stops and restarts the Docker web container around
    the restore, as the owners (D-206, D-209)."""
    tasks = script("tasks.py")
    ran, logins = [], []

    def remember(command, **options):
        ran.append([Path(command[0]).name, *command[1:]])
        logins.append((options.get("env") or {}).get("TIMESHEET_DB_LOGIN"))

    monkeypatch.setattr(tasks, "run", remember)
    monkeypatch.setattr(tasks, "ROOT", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TIMESHEET_ENV_FILE", raising=False)
    monkeypatch.setattr(tasks.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    up = ["docker", "compose", "up", "--detach", "--wait", "db"]

    with pytest.raises(SystemExit, match="docker.env is missing"):
        tasks.main(["database"])
    (tmp_path / "docker.env").write_text("")
    assert not tasks.database_address_set()
    for name in ("database", "run", "test-fast", "e2e", "migrate", "demo", "backup"):
        ran.clear()
        monkeypatch.setattr(tasks, "needs", lambda tool, task: None)
        assert tasks.main([name]) == 0, name
        assert ran[0] == up, name
    assert ran[-1][-1] == "backup_databases" and "TIMESHEET_DB_LOGIN=owner" in ran[-1]  # T-465

    (tmp_path / ".env").write_text("# a comment\nDATABASE_URL=postgres://elsewhere/timesheet\n")
    assert tasks.database_address_set()
    ran.clear()
    assert tasks.main(["database"]) == 0 and ran == []
    assert "nothing to start" in capsys.readouterr().out
    (tmp_path / ".env").unlink()
    monkeypatch.setenv("DATABASE_URL", "postgres://elsewhere/timesheet")
    assert tasks.database_address_set()
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(SystemExit, match="Name the backup folder"):
        tasks.main(["restore"])
    monkeypatch.setattr(tasks, "web_is_running", lambda: True)
    (tmp_path / ".env").write_text("DJANGO_SECRET_KEY=your-own\n")  # settings here: no container
    ran.clear(), logins.clear()
    assert tasks.main(["restore", "backups/postgres/2026-12-14_103000"]) == 0
    assert ran[1] == ["docker", "compose", "stop", "web"] and ran[-1] == [
        "docker", "compose", "start", "web",
    ]  # fmt: skip
    assert ran[2][-2:] == ["restore_databases", "backups/postgres/2026-12-14_103000"]
    assert logins[2] == "owner"


def test_backup_and_restore_on_a_docker_only_copy(monkeypatch, tmp_path, capsys):
    """T-465: on a copy used with Docker only (docker.env, no .env, no database address) backup
    and restore run in a one-off container of the app's image (docker compose run --rm), as the
    databases' owners, with docker.env's settings read by the container, never here: nothing
    shown holds a setting's value. The backups folder is shared (made first; the container
    writes as you, except on Windows); --dir and a backup outside backups/ are shared too, the
    latter read-only; a folder that isn't there is refused; the web container stops and starts
    around a restore. With .env (your own set-up) both run here as before (D-222, D-209)."""
    tasks = script("tasks.py")
    ran, logins = [], []

    def remember(command, **options):
        ran.append([Path(command[0]).name, *command[1:]])
        logins.append((options.get("env") or {}).get("TIMESHEET_DB_LOGIN"))

    monkeypatch.setattr(tasks, "run", remember)
    monkeypatch.setattr(tasks, "ROOT", tmp_path)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("TIMESHEET_ENV_FILE", raising=False)
    monkeypatch.setattr(tasks.shutil, "which", lambda tool: f"/usr/bin/{tool}")
    monkeypatch.setattr(tasks, "web_is_running", lambda: True)
    secret = "never-shown-" + "s3cr3t" * 8
    (tmp_path / "docker.env").write_text(
        f"DJANGO_SECRET_KEY={secret}\nMAIN_DB_OWNER_PASSWORD={secret}\n"
    )
    you = ["--user", f"{os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
    shared = ["--volume", f"{tmp_path / 'backups'}:/app/backups"]
    container = ["docker", "compose", "run", "--rm", "-T", *you, *shared]
    as_owner = ["--env", "TIMESHEET_DB_LOGIN=owner", "web", "python", "manage.py"]

    assert tasks.settings_only_in_docker()
    assert tasks.main(["backup"]) == 0
    assert ran == [
        ["docker", "compose", "up", "--detach", "--wait", "db"],
        [*container, *as_owner, "backup_databases"],
    ]
    assert (tmp_path / "backups" / "postgres").is_dir()
    ran.clear()
    assert tasks.main(["backup", "--dir", "usb/timesheet"]) == 0
    usb = tmp_path / "usb" / "timesheet"
    assert ran[-1] == [*container, "--volume", f"{usb}:/backup-to", *as_owner,
                       "backup_databases", "--dir", "/backup-to"]  # fmt: skip
    assert usb.is_dir()

    inside = tmp_path / "backups" / "postgres" / "2026-12-14_103000"
    inside.mkdir()
    ran.clear()
    assert tasks.main(["restore", "backups/postgres/2026-12-14_103000"]) == 0
    assert ran[1] == ["docker", "compose", "stop", "web"]
    assert ran[2] == [*container, *as_owner, "restore_databases",
                      "/app/backups/postgres/2026-12-14_103000"]  # fmt: skip
    assert ran[3] == ["docker", "compose", "start", "web"]
    outside = tmp_path / "usb" / "2026-12-01_090000"
    outside.mkdir()
    ran.clear()
    assert tasks.main(["restore", str(outside), "--yes"]) == 0
    assert ran[2] == [*container, "--volume", f"{outside}:/restore-from:ro", *as_owner,
                      "restore_databases", "/restore-from", "--yes"]  # fmt: skip
    with pytest.raises(SystemExit, match="There is no folder backups/postgres/nope"):
        tasks.main(["restore", "backups/postgres/nope"])
    assert secret not in repr(ran) + capsys.readouterr().out
    assert not any(logins)  # TIMESHEET_DB_LOGIN goes into the container, nowhere else

    (tmp_path / ".env").write_text("DJANGO_SECRET_KEY=your-own\n")  # your own set-up
    assert not tasks.settings_only_in_docker()
    ran.clear(), logins.clear()
    assert tasks.main(["backup"]) == 0 and ran[-1][1:] == ["manage.py", "backup_databases"]
    assert tasks.main(["restore", "backups/postgres/2026-12-14_103000"]) == 0
    assert ran[-2][1:] == ["manage.py", "restore_databases", "backups/postgres/2026-12-14_103000"]
    assert logins[1] == logins[-2] == "owner"


def test_tasks_wait_for_the_start_up(monkeypatch, tmp_path, capsys):
    """T-442: in Docker, demo and the reminder tasks wait while the web container is still
    preparing the databases (both checked with `migrate --check`, which the app login may run),
    then go on; after two minutes they stop with one line, "the app is still starting, try
    again in a moment", never a traceback; on your own computer they start the database and
    migrate first (D-214)."""
    tasks = script("tasks.py")
    ran, checks, slept = [], [], []
    monkeypatch.setattr(tasks, "run", lambda command, **options: ran.append(command[1:]))
    monkeypatch.setattr(tasks.time, "sleep", slept.append)
    answers = iter([1, 0, 1, 0, 0])  # main not ready; main ready, payroll not; both ready

    def check(command, **options):
        checks.append(command[1:])
        return SimpleNamespace(returncode=next(answers))

    monkeypatch.setattr(tasks.subprocess, "run", check)
    monkeypatch.setattr(tasks, "database_address_set", lambda: True)  # in the container
    assert tasks.main(["demo"]) == 0
    assert checks[0] == ["manage.py", "migrate", "--check"]
    assert ["manage.py", "migrate", "--check", "--database=payroll"] in checks
    assert ran == [["manage.py", "seed_demo"]] and slept == [2, 2]
    assert "The app is still starting; demo waits until it is ready" in capsys.readouterr().out

    monkeypatch.setattr(
        tasks.subprocess, "run", lambda command, **options: SimpleNamespace(returncode=1)
    )
    ran.clear()
    with pytest.raises(SystemExit, match="still starting .* try again in a moment"):
        tasks.main(["reminders-dry-run"])
    assert ran == []

    monkeypatch.setattr(tasks, "database_address_set", lambda: False)  # your own computer
    monkeypatch.setattr(tasks, "task_database", lambda extra: ran.append(["database"]))
    assert tasks.main(["reminders"]) == 0
    assert ran == [
        ["database"],
        ["manage.py", "migrate"],
        ["manage.py", "migrate", "--database=payroll"],
        ["manage.py", "send_timesheet_reminders"],
    ]

    from django.core.management import call_command

    from apps.directory.management.commands import migrate as migrate_command

    as_app = SimpleNamespace(
        DATABASES={"default": {"USER": settings.DATABASE_APP_USERS["default"]}},
        DATABASE_APP_USERS=settings.DATABASE_APP_USERS,
    )
    monkeypatch.setattr(migrate_command, "settings", as_app)
    monkeypatch.setattr(migrate_command.DjangoMigrate, "handle", lambda self, *a, **o: "looked")
    assert call_command("migrate", "--check", verbosity=0) == "looked"  # read-only: allowed
