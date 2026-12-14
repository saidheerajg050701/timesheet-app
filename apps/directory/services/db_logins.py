"""What each database's APP login may do (Change 17, D-208): the only place it is set.

Every database has an OWNER login, which builds the tables (migrations) and makes backups, and
an APP login, which the app runs with. After every migration (`post_migrate`, so also in the
tests' own databases and after a restore) the owner gives the app login exactly this:

- read, add, change and delete rows in every table: the app's daily work;
- only read and add in the append-only tables below — never change or delete a row there;
- only read the list of migrations;
- nothing else: no new, changed or dropped table, and nobody else may create anything in the
  schema.

This is one of the two places with SQL written by hand (the other is apps/payroll/services/
locks.py): rights are a PostgreSQL matter that Django has no words for.
"""

from django.apps import apps
from django.conf import settings
from django.db import connections, router

# Rows that are history: the audit log and who viewed pay (main database), pay records (payroll
# database). Django refuses to change them, too; this makes the database refuse it (D-207, D-208).
APPEND_ONLY = (("audit", "AuditLog"), ("audit", "PayView"), ("compensation", "PayRecord"))
READ_ONLY_TABLES = ("django_migrations",)


def append_only_tables(alias):
    """The append-only tables that live in the database `alias`."""
    models = [apps.get_model(*name) for name in APPEND_ONLY]
    return sorted(m._meta.db_table for m in models if router.db_for_write(m) == alias)


def separate_logins(alias):
    """True when the database has an app login of its own, apart from its owner."""
    return settings.DATABASE_APP_USERS[alias] != settings.DATABASE_OWNERS[alias]


def statements(alias):
    """The SQL that gives the app login of `alias` its rights, in order."""
    quote = connections[alias].ops.quote_name
    app = quote(settings.DATABASE_APP_USERS[alias])
    rows = "SELECT, INSERT, UPDATE, DELETE"
    return [
        "REVOKE ALL ON SCHEMA public FROM PUBLIC",
        f"GRANT USAGE ON SCHEMA public TO {app}",
        f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {app}",
        f"GRANT {rows} ON ALL TABLES IN SCHEMA public TO {app}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app}",
        *(f"REVOKE INSERT, UPDATE, DELETE ON {quote(t)} FROM {app}" for t in READ_ONLY_TABLES),
        *(f"REVOKE UPDATE, DELETE ON {quote(t)} FROM {app}" for t in append_only_tables(alias)),
    ]


def set_rights(alias):
    """Give the app login of `alias` its rights. Run as the owner; nothing to do when the app
    runs with the owner's login (a setup from before Change 17: warning directory.W004)."""
    if not separate_logins(alias):
        return False
    with connections[alias].cursor() as cursor:
        for statement in statements(alias):
            cursor.execute(statement)
    return True


def after_migrate(sender, using, **kwargs):
    """post_migrate: once per `migrate` of a database (sent for the directory app)."""
    set_rights(using)
