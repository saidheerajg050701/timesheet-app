"""Backup and restore of both databases together (Change 17, D-209)."""

import json
import stat
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections

from apps.audit.models import AuditLog
from apps.compensation.models import PayRecord
from apps.compensation.services.pay import add_pay
from apps.directory.management.commands import backup_databases as backup_command
from apps.directory.models import Employee
from apps.directory.services import backups
from apps.directory.services.backups import BackupRefused, check_backup
from tests.factories import EmployeeFactory

TODAY = date(2026, 10, 21)


def rights(alias, table):
    app = settings.DATABASE_APP_USERS[alias]
    with connections[alias].cursor() as cursor:
        cursor.execute(
            "SELECT has_table_privilege(%s, %s, 'INSERT'), has_table_privilege(%s, %s, 'UPDATE')",
            [app, table, app, table],
        )
        return cursor.fetchone()


@pytest.mark.django_db(databases=["default", "payroll"], transaction=True)
def test_a_full_restore_brings_both_databases_back(tmp_path):
    """T-427: the restore rehearsal. `backup_databases` writes both databases into one new
    folder — main.dump, payroll.dump and backup.json with their sizes and checksums, readable
    by this computer's user only; after changes in both databases `restore_databases` puts
    both back as they were, rows and the app login's rights alike, after taking a safety
    backup of what it replaced (D-209)."""
    hr = EmployeeFactory(employee_code="HR1", is_admin=True)
    dev = EmployeeFactory(employee_code="DEV1", first_name="John")
    add_pay(hr, dev, "HOURLY", None, Decimal("50"), date(2026, 1, 4), today=TODAY)

    out = StringIO()
    call_command("backup_databases", "--dir", str(tmp_path / "backups"), stdout=out)
    (folder,) = (tmp_path / "backups").iterdir()
    assert "holds salaries and rates" in out.getvalue()
    manifest = json.loads((folder / "backup.json").read_text())
    assert set(manifest["databases"]) == {"default", "payroll"}
    assert sorted(p.name for p in folder.iterdir()) == ["backup.json", "main.dump", "payroll.dump"]
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in folder.iterdir())

    Employee.objects.filter(pk=dev.pk).update(first_name="Changed")
    EmployeeFactory(employee_code="NEW1")
    with connections["payroll"].cursor() as cursor:  # these tests run as the owners
        cursor.execute("DELETE FROM compensation_payrecord")
    assert not PayRecord.objects.exists()

    call_command(
        "restore_databases", str(folder), "--yes", "--safety-dir", str(tmp_path / "safety"),
        stdout=StringIO(),
    )  # fmt: skip
    assert Employee.objects.get(pk=dev.pk).first_name == "John"
    assert not Employee.objects.filter(employee_code="NEW1").exists()
    assert PayRecord.objects.get().hourly_rate == Decimal("50.00")
    assert AuditLog.objects.filter(entity_type="Pay").count() == 1
    assert rights("default", "audit_auditlog") == (True, False)
    assert rights("payroll", "compensation_payrecord") == (True, False)
    assert rights("default", "directory_employee") == (True, True)
    (safety,) = (tmp_path / "safety").iterdir()
    assert safety.name.endswith("-before-restore") and check_backup(safety)


def test_a_restore_refuses_anything_but_a_whole_unchanged_backup(tmp_path, monkeypatch):
    """T-428: a restore refuses a folder that isn't a backup, a backup without one of the two
    databases, a missing or changed file, and an answer other than "restore"; without
    PostgreSQL's tools of the server's version and without the Docker database it says what to
    install; while the app is connected it refuses; when the second database fails, the first
    is put back from the safety backup (D-209)."""
    folder = tmp_path / "2026-12-14_103000"
    folder.mkdir()
    with pytest.raises(BackupRefused, match="not a backup"):
        check_backup(folder)
    for name in backups.FILES.values():
        (folder / name).write_bytes(b"dump of " + name.encode())
    entries = {
        alias: {
            "file": name,
            "bytes": len(f"dump of {name}"),
            "sha256": backups.checksum(folder / name),
        }
        for alias, name in backups.FILES.items()
    }

    def manifest(databases):
        (folder / "backup.json").write_text(
            json.dumps(
                {"kind": backups.KIND, "made": "2026-12-14T10:30:00", "databases": databases}
            )
        )

    manifest({"default": entries["default"]})
    with pytest.raises(BackupRefused, match="both databases"):
        check_backup(folder)
    manifest(entries)
    assert check_backup(folder)["made"] == "2026-12-14T10:30:00"
    (folder / "payroll.dump").write_bytes(b"dump of payroll.dumq")
    with pytest.raises(BackupRefused, match="payroll.dump is not the file"):
        check_backup(folder)
    (folder / "payroll.dump").unlink()
    with pytest.raises(BackupRefused, match="payroll.dump is missing"):
        check_backup(folder)
    (folder / "payroll.dump").write_bytes(b"dump of payroll.dump")

    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    with pytest.raises(CommandError, match="Nothing was restored"):
        call_command("restore_databases", str(folder), stdout=StringIO())

    failing = backups.Tools(("false",), "127.0.0.1", "5432")  # a tool that always fails
    with pytest.raises(BackupRefused, match="pg_dump failed for the payroll database"):
        backups.run(failing, "payroll", "pg_dump")
    with pytest.raises(BackupRefused, match="Restoring the default database failed"):
        backups.psql(failing, "default", b"")
    monkeypatch.setattr(
        backup_command, "back_up", lambda folder: (_ for _ in ()).throw(BackupRefused("no"))
    )
    with pytest.raises(CommandError, match="no"):
        call_command("backup_databases", stdout=StringIO())
    monkeypatch.undo()
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")

    monkeypatch.setattr(backups, "server_major", lambda alias: 18)
    monkeypatch.setattr(backups.shutil, "which", lambda tool: None)
    assert backups.installed_major() == 0 and backups.docker_database() is None
    monkeypatch.undo()
    monkeypatch.setattr(backups, "server_major", lambda alias: 18)
    monkeypatch.setattr(backups, "installed_major", lambda: 18)
    assert backups.tools_for("payroll").prefix == ()  # installed tools of the right version
    monkeypatch.setattr(backups, "installed_major", lambda: 14)
    monkeypatch.setattr(backups, "docker_database", lambda: None)
    with pytest.raises(BackupRefused, match="PostgreSQL 18's tools"):
        backups.tools_for("default")
    monkeypatch.setattr(backups, "docker_database", lambda: ("127.0.0.1", "1"))
    with pytest.raises(BackupRefused):  # a Docker database, but not the one in the settings
        backups.tools_for("default")

    monkeypatch.setattr(backups, "app_connections", lambda alias: 1)
    with pytest.raises(BackupRefused, match="The app is connected"):
        backups.restore(folder)
    monkeypatch.setattr(backups, "app_connections", lambda alias: 0)
    monkeypatch.setattr(backups, "back_up", lambda *args, **kwargs: tmp_path / "safety")
    replaced = []

    def replace(alias, source):
        replaced.append((alias, source.name))
        if alias == "default" and source == folder:
            raise BackupRefused("the main database failed")

    monkeypatch.setattr(backups, "replace", replace)
    with pytest.raises(BackupRefused, match="main database failed"):
        backups.restore(folder)
    assert replaced == [("payroll", folder.name), ("default", folder.name), ("payroll", "safety")]
