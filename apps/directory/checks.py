"""System checks: the secret key must not be the example from .env.example (D-145); both
databases must sort text in "C" order (D-188) and have logins of their own (D-205, D-208).

runserver, migrate, seed_demo and every other management command run the checks first, so a
copied-but-unchanged .env is caught before anything starts. The key itself is never printed.
"""

from django.conf import settings
from django.core.checks import Error, Tags, Warning, register
from django.db import connections

EXAMPLE_SECRET_KEY = "change-me-to-a-long-random-string"  # the value in .env.example
MIN_SECRET_KEY_LENGTH = 50  # as Django's own deploy check (security.W009)
HINT = (
    'Generate a secret key: uv run python -c "import secrets; print(secrets.token_urlsafe(50))"'
    " and paste it into .env (in Docker: docker.env) as DJANGO_SECRET_KEY."
)


def secret_key_problem(key):
    """Why `key` isn't a real secret key, or None."""
    if key == EXAMPLE_SECRET_KEY:
        return "DJANGO_SECRET_KEY is still the example value from .env.example."
    if len(key) < MIN_SECRET_KEY_LENGTH:
        return (
            f"DJANGO_SECRET_KEY is only {len(key)} characters "
            f"(use {MIN_SECRET_KEY_LENGTH} or more)."
        )
    return None


@register()
def secret_key_is_not_the_example(app_configs, **kwargs):
    """A warning while developing (DEBUG on); an error for daily use (DEBUG off), which stops
    runserver and the other commands."""
    problem = secret_key_problem(settings.SECRET_KEY)
    if problem is None:
        return []
    if settings.DEBUG:
        return [Warning(problem, hint=HINT, id="directory.W001")]
    return [Error(problem, hint=HINT, id="directory.E001")]


@register()
def payroll_database_has_its_own_login(app_configs, **kwargs):
    """A warning when both databases are opened with one user: whoever gets that password then
    reads pay and the payroll registers, too (D-205, D-207). Production settings refuse it."""
    if settings.DATABASE_APP_USERS["default"] != settings.DATABASE_APP_USERS["payroll"]:
        return []
    return [
        Warning(
            "The main and the payroll database are opened with the same database user.",
            hint="Give the payroll database its own logins: docker.env.example and "
            "docs/runbooks/backup-restore.md show how. In Docker: docs/runbooks/docker.md.",
            id="directory.W003",
        )
    ]


@register()
def app_login_is_not_the_owner(app_configs, **kwargs):
    """A warning when the app runs with the login that owns the tables: it could then change or
    drop them, and change or delete the audit log (D-208). Production settings refuse it."""
    same = [
        alias
        for alias, user in settings.DATABASE_APP_USERS.items()
        if user == settings.DATABASE_OWNERS[alias]
    ]
    if not same:
        return []
    return [
        Warning(
            f"The {' and '.join(same)} database is opened with the login that owns its tables.",
            hint="Give each database an owner login (migrations) and an app login (the app): "
            "copy the database lines of docker.env.example (docs/runbooks/docker.md).",
            id="directory.W004",
        )
    ]


def sorts_in_c_order(connection):
    """True when the database orders text by its characters' codes ("C" order), as Python's
    sorted() does: capitals before small letters."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 'B' < 'a' AND 'Z' < 'a' AND 'De' < 'de'")
        return bool(cursor.fetchone()[0])


@register(Tags.database)
def text_sorts_in_c_order(app_configs, databases=None, **kwargs):
    """A warning (migrate and `check --database` run it) when a database is not in "C" order:
    lists sorted by name — the pay register, reports, people — would then come out in another
    order than Python sorts them, and a register could change order when it is finalized."""
    return [
        Warning(
            f'The "{alias}" PostgreSQL database does not sort text in "C" order.',
            hint="Create both databases with LC_COLLATE 'C' (for example: CREATE DATABASE … "
            "TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C'). See docs/architecture.md.",
            id="directory.W002",
        )
        for alias in databases or []
        if not sorts_in_c_order(connections[alias])
    ]
