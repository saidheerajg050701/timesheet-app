"""One payroll writer at a time (Refactor R4b, D-188).

SQLite lets only one transaction write to payroll.sqlite3 at a time, and the payroll rules were
written with that in mind: "is this period already finalized?", "the next free EXP- number",
"is this batch already paid?" are read and then written in one transaction. PostgreSQL lets
two such transactions run side by side, and both could then pass the same check. one_writer()
keeps SQLite's rule on PostgreSQL: the second transaction waits until the first has finished
and then sees what it did.
"""

from django.db import connections

LOCK_ID = 7_415_001  # any fixed number: the name of this lock inside the payroll database


def one_writer():
    """Call first inside `transaction.atomic(using="payroll")`. Held until that transaction
    ends. Nothing to do on SQLite."""
    connection = connections["payroll"]
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_ID])
