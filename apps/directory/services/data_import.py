"""Run one import of real data (Change 16, D-203): the same steps for teams, employees, projects
and pay. What a file must hold and what it changes is each import's own service.

No import emails anyone or makes a login account: people get one through an invitation (D-198).
"""

from dataclasses import dataclass

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.notifications.services.switch import suppressed
from apps.payroll.services.locks import both_databases

DEMO_ENTITY = "DemoData"  # the audit row seed_demo writes


@dataclass(frozen=True)
class Upload:
    """A file that was read and is ready to be checked or imported."""

    name: str
    columns: list
    rows: list


def check(run, upload, *, actor):
    """The preview: everything is done and rolled back. Raises ImportRefused with every error."""
    with suppressed():
        return run(upload.rows, columns=upload.columns, actor=actor, dry_run=True)


def confirm(key, run, upload, *, actor, then=None):
    """Import the whole file or nothing, checked again, with one audit row for the file next to
    the rows for what changed. Pay is in the payroll database: both databases or neither (D-207).
    `then()` runs in the same step, e.g. saving the column matching (D-210)."""
    with suppressed(), both_databases():
        result = run(upload.rows, columns=upload.columns, actor=actor)
        counts = {name: value for name, value in vars(result).items() if isinstance(value, int)}
        for name in ("ending", "leaving", "missing"):  # employees (D-212): how many, never who
            if isinstance(getattr(result, name, None), list):
                counts[name] = len(getattr(result, name))
        record(
            AuditLog.Action.IMPORT,
            "Import",
            key,
            actor=actor,
            after={"file": upload.name[:200], "lines": len(upload.rows), **counts},
        )
        if then is not None:
            then()
    return result


def holds_demo_company():
    return AuditLog.objects.filter(entity_type=DEMO_ENTITY).exists()
