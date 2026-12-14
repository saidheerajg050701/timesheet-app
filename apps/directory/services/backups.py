"""Back up and restore BOTH databases together (Change 17, D-209).

A backup is a folder `backups/postgres/<date-time>/` with `main.dump` and `payroll.dump`
(PostgreSQL's own pg_dump, custom format) and `backup.json`, which names both files with their
size and checksum. The files hold salaries, rates and everything else: keep them encrypted and
off this computer (docs/runbooks/backup-restore.md).

- A backup holds the payroll writer lock (locks.one_writer) while both databases are dumped, so
  no pay change, payroll record or register is written in between. Payroll is dumped first.
- A restore takes a whole backup folder, never one file: it refuses unless both files are there,
  named in backup.json and unchanged. It first takes a safety backup, then replaces each database
  in one transaction (as its owner); if the second fails, both are put back from the safety
  backup. The app must not be connected meanwhile (tasks.py restore stops the web container).

PostgreSQL's tools must be of the server's version or newer: installed ones when they are (both
Docker images have them), else those inside the Docker `db` container (your own computer). A
copy used with Docker only runs backup and restore in a one-off app container (tasks.py, D-222).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

from apps.payroll.services.locks import one_writer

FILES = {"payroll": "payroll.dump", "default": "main.dump"}  # payroll first (D-209)
MANIFEST = "backup.json"
KIND = "timesheet-app backup"
LOCK_TIMEOUT = "10s"


class BackupRefused(Exception):
    """A backup or restore that must not go ahead; the message says why and what to do."""


def default_folder():
    return Path(settings.BASE_DIR) / "backups" / "postgres"


def shown(folder):
    """A folder as people read it: relative to the project folder when inside it — the same on
    this computer and in the one-off container that shares backups/ (D-222)."""
    folder = Path(folder).resolve()
    base = Path(settings.BASE_DIR).resolve()
    return str(folder.relative_to(base)) if folder.is_relative_to(base) else str(folder)


# --- PostgreSQL's tools --------------------------------------------------------------------


@dataclass(frozen=True)
class Tools:
    """How to run pg_dump, pg_restore and psql for one database: installed, or in Docker."""

    prefix: tuple  # () or ("docker", "compose", "exec", "-T", "-e", "PGPASSWORD", "db")
    host: str
    port: str

    def command(self, tool, alias, *arguments):
        database = settings.DATABASES[alias]
        login = ("-h", self.host, "-p", self.port, "-U", database["USER"])
        return [*self.prefix, tool, *login, *arguments]

    def environment(self, alias):
        return {**os.environ, "PGPASSWORD": settings.DATABASES[alias].get("PASSWORD") or ""}


def server_major(alias):
    with connections[alias].cursor() as cursor:
        cursor.execute("SHOW server_version_num")
        return int(cursor.fetchone()[0]) // 10000


def installed_major():
    if not all(shutil.which(tool) for tool in ("pg_dump", "pg_restore", "psql")):
        return 0
    answer = subprocess.run(["pg_dump", "--version"], capture_output=True, text=True).stdout
    found = re.search(r"(\d+)", answer)
    return int(found[1]) if found else 0


def docker_database():
    """(host, port) the Docker `db` container publishes, or None when it isn't running here."""
    if not shutil.which("docker"):
        return None
    answer = subprocess.run(
        ["docker", "compose", "port", "db", "5432"], capture_output=True, text=True
    )
    found = re.fullmatch(r"(\S+):(\d+)", answer.stdout.strip())
    return (found[1], found[2]) if answer.returncode == 0 and found else None


def tools_for(alias):
    database = settings.DATABASES[alias]
    host, port = database.get("HOST") or "127.0.0.1", str(database.get("PORT") or 5432)
    needed = server_major(alias)
    if installed_major() >= needed:
        return Tools((), host, port)
    published = docker_database()
    if published and published[1] == port and host in ("127.0.0.1", "localhost"):
        in_docker = ("docker", "compose", "exec", "-T", "-e", "PGPASSWORD", "db")
        return Tools(in_docker, "127.0.0.1", "5432")
    raise BackupRefused(
        f"PostgreSQL {needed}'s tools (pg_dump, pg_restore, psql) are needed: install them, or "
        "use the Docker database (make backup / make restore start it). In a container, build "
        "its image again: docker compose up -d --build."
    )


def run(tools, alias, tool, *arguments, stdin=None, stdout=None):
    answer = subprocess.run(
        tools.command(tool, alias, *arguments),
        stdin=stdin,
        stdout=stdout or subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=tools.environment(alias),
    )
    if answer.returncode != 0:  # the tool's own words; never a password (none is on the line)
        raise BackupRefused(f"{tool} failed for the {alias} database: {answer.stderr.decode()}")
    return answer


# --- back up -------------------------------------------------------------------------------


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def back_up(folder=None, *, label=""):
    """Dump both databases into a new folder inside `folder`; return that folder."""
    made = timezone.now()
    name = made.strftime("%Y-%m-%d_%H%M%S") + (f"-{label}" if label else "")
    target = Path(folder or default_folder()) / name
    target.mkdir(parents=True, exist_ok=False)
    target.chmod(0o700)  # pay inside: this computer's user only
    manifest = {"kind": KIND, "made": made.isoformat(), "databases": {}}
    with transaction.atomic(using="payroll"):
        one_writer()  # nothing writes payroll or pay until both are dumped
        for alias, file_name in FILES.items():
            tools, path = tools_for(alias), target / file_name
            with path.open("wb") as out:
                name = settings.DATABASES[alias]["NAME"]
                run(tools, alias, "pg_dump", "-Fc", "-d", name, stdout=out)
            manifest["databases"][alias] = {
                "file": file_name,
                "database": settings.DATABASES[alias]["NAME"],
                "bytes": path.stat().st_size,
                "sha256": checksum(path),
            }
    (target / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    for path in target.iterdir():
        path.chmod(0o600)
    return target


# --- restore -------------------------------------------------------------------------------


def check_backup(folder):
    """The backup's manifest, or BackupRefused: both databases' files, named in backup.json,
    unchanged."""
    folder = Path(folder)
    try:
        manifest = json.loads((folder / MANIFEST).read_text())
    except (OSError, ValueError):
        raise BackupRefused(
            f"{folder} is not a backup of this app: {MANIFEST} is missing."
        ) from None
    databases = manifest.get("databases") or {}
    if manifest.get("kind") != KIND or set(databases) != set(FILES):
        raise BackupRefused(
            "A backup must hold both databases, main and payroll, from the same moment: "
            "one is never restored without the other."
        )
    for alias, file_name in FILES.items():
        entry, path = databases[alias], folder / file_name
        if entry.get("file") != file_name or not path.is_file():
            raise BackupRefused(f"{file_name} is missing: both databases are restored, or neither.")
        if path.stat().st_size != entry.get("bytes") or checksum(path) != entry.get("sha256"):
            raise BackupRefused(
                f"{file_name} is not the file that was backed up (its checksum differs)."
            )
    return manifest


def app_connections(alias):
    """How many sessions of the app login are connected to the database `alias`."""
    with connections[alias].cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datname = %s AND usename = %s",
            [settings.DATABASES[alias]["NAME"], settings.DATABASE_APP_USERS[alias]],
        )
        return cursor.fetchone()[0]


def replace(alias, folder):
    """Replace the database `alias` with its dump in `folder`, in one transaction, as its owner:
    everything the owner owns is dropped and the dump read in; an error undoes it all."""
    tools = tools_for(alias)
    dump = Path(folder) / FILES[alias]
    with dump.open("rb") as file:
        script = run(tools, alias, "pg_restore", "--no-owner", "-f", "-", stdin=file).stdout
    psql(tools, alias, script)


def psql(tools, alias, script):
    """Run the restore script as the owner: drop what it owns, read the dump in, all in one
    transaction (an error undoes it all)."""
    answer = subprocess.run(
        tools.command(
            "psql",
            alias,
            "-X",
            "-q",
            "--single-transaction",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            settings.DATABASES[alias]["NAME"],
            "-c",
            f"SET lock_timeout = '{LOCK_TIMEOUT}'",
            "-c",
            "DROP OWNED BY CURRENT_USER",
            "-f",
            "-",
        ),
        input=script,
        capture_output=True,
        env=tools.environment(alias),
    )
    if answer.returncode != 0:
        raise BackupRefused(f"Restoring the {alias} database failed: {answer.stderr.decode()}")


def restore(folder, *, safety_folder=None):
    """Put both databases back as they were in the backup `folder`. Returns the safety backup
    taken first. Run as the owners (TIMESHEET_DB_LOGIN=owner)."""
    check_backup(folder)
    for alias in FILES:
        if app_connections(alias):
            raise BackupRefused(
                f"The app is connected to the {alias} database: stop it first "
                "(make restore stops the Docker web container by itself)."
            )
    safety = back_up(safety_folder or default_folder(), label="before-restore")
    done = []
    try:
        for alias in FILES:
            replace(alias, folder)
            done.append(alias)
    except BackupRefused:
        for alias in done:
            replace(alias, safety)
        raise
    finally:
        for alias in FILES:
            connections[alias].close()
    return safety
