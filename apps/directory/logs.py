"""What the app writes to the console when something goes wrong (Refactor R4c, D-195).

A server error is logged with its traceback: the files, lines and functions that led to it, and
the kind of error. What is never logged: the form that was sent (so no password and no pay),
local variables, and the text of a database error — PostgreSQL quotes the row it refused, which
can hold a salary (D-167)."""

import logging
import traceback

from django.db import Error as DatabaseError

HIDDEN = "(details not logged: a database error can quote the data it refused)"


def describe(error):
    """One line for an exception: its kind and its message, the message hidden for database
    errors."""
    kind = type(error).__name__
    if isinstance(error, DatabaseError) or type(error).__module__.startswith(
        ("psycopg", "sqlite3")
    ):
        return f"{kind}: {HIDDEN}"
    text = str(error)
    return f"{kind}: {text}" if text else kind


class TracebackFormatter(logging.Formatter):
    """`time LEVEL logger: message`, then the traceback without any data."""

    def __init__(self):
        super().__init__("%(asctime)s %(levelname)s %(name)s: %(message)s")

    def formatException(self, ei):
        error = ei[1]
        lines = ["Traceback (most recent call last):\n", *traceback.format_tb(ei[2])]
        lines.append(describe(error) + "\n")
        cause, seen = error.__cause__ or error.__context__, {id(error)}
        while cause is not None and id(cause) not in seen:  # what it was caused by, kinds only
            seen.add(id(cause))
            lines.append(f"  caused by {describe(cause)}\n")
            cause = cause.__cause__ or cause.__context__
        return "".join(lines).rstrip("\n")
