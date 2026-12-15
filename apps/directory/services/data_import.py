"""Run one import of real data (Change 16, D-203): the same steps for teams, employees, projects,
tasks and pay. What a file must hold and what it changes is each import's own service.

The check also says what is big about a file (Change 22, D-233): it runs the import, measures the
data before and after (upload_warnings) and undoes it all. A file with warnings is imported only
when HR has ticked "I have checked this" — confirm() refuses it otherwise.

No import emails anyone or makes a login account: people get one through an invitation (D-198).
"""

from dataclasses import dataclass

from apps.audit.models import AuditLog
from apps.audit.services.log import record
from apps.directory.services import upload_warnings
from apps.directory.services.uploads import ImportRefused
from apps.notifications.services.switch import suppressed
from apps.payroll.services.locks import both_databases, roll_back_both

DEMO_ENTITY = "DemoData"  # the audit row seed_demo writes


@dataclass(frozen=True)
class Upload:
    """A file that was read and is ready to be checked or imported."""

    name: str
    columns: list
    rows: list


UNTICKED = 'This file makes big changes: tick "I have checked this" to import it.'


def check(key, run, upload, *, actor):
    """The preview: (result, warnings). Everything is done, measured and rolled back in both
    databases. Raises ImportRefused with every error."""
    with suppressed(), both_databases():
        before = upload_warnings.measure(key)
        result = run(upload.rows, columns=upload.columns, actor=actor)
        after = upload_warnings.measure(key)
        roll_back_both()
    return result, upload_warnings.warnings(key, before, after)


def confirm(key, run, upload, *, actor, then=None, warnings=(), ticked=False):
    """Import the whole file or nothing, checked again, with one audit row for the file next to
    the rows for what changed. Pay is in the payroll database: both databases or neither (D-207).
    `then()` runs in the same step, e.g. saving the column matching (D-210). A file the check
    warned about is refused unless `ticked` (D-233)."""
    if warnings and not ticked:
        raise ImportRefused([UNTICKED])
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
