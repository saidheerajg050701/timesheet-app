"""One payroll writer at a time (Refactor R4b, D-188), and one step across both databases
(Change 17, D-207).

The payroll rules read and then write in one transaction: "is this period already finalized?",
"the next free EXP- number", "is this batch already paid?". PostgreSQL lets two such
transactions run side by side, and both could then pass the same check. one_writer() makes the
second one wait until the first has finished, so it sees what the first did.
"""

from contextlib import contextmanager

from django.db import connections, transaction

LOCK_ID = 7_415_001  # any fixed number: the name of this lock inside the payroll database
PAYROLL_DB = "payroll"


def one_writer():
    """Call first inside `transaction.atomic(using="payroll")`. Held until that transaction
    ends."""
    with connections[PAYROLL_DB].cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_ID])


@contextmanager
def both_databases():
    """One step that writes to both databases: pay (payroll) and its audit rows (main). An error
    inside undoes both. PostgreSQL can't commit two databases at once; the main database commits
    first, so a pay change never exists without its audit row (D-207)."""
    with transaction.atomic(using=PAYROLL_DB):
        one_writer()
        with transaction.atomic():
            yield


def roll_back_both():
    """For a preview inside both_databases(): undo everything in both databases at its end."""
    transaction.set_rollback(True)
    transaction.set_rollback(True, using=PAYROLL_DB)
