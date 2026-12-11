"""System checks: the secret key must not be the example from .env.example (D-145); a
PostgreSQL database must sort text the way SQLite does (D-188).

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
    """A warning when both PostgreSQL databases are opened with one user: whoever gets that
    password then reads the payroll registers, too (D-205). Production settings refuse it.
    SQLite files have no users."""
    main, payroll = settings.DATABASES["default"], settings.DATABASES["payroll"]
    if "postgresql" not in payroll["ENGINE"] or main.get("USER") != payroll.get("USER"):
        return []
    return [
        Warning(
            "The main and the payroll database are opened with the same database user.",
            hint="Give the payroll database its own user and password: docker.env.example and "
            "docs/handover.md show how. In Docker: docs/runbooks/docker.md.",
            id="directory.W003",
        )
    ]


def sorts_like_sqlite(connection):
    """True when the database orders text by its characters' codes ("C" order), as SQLite and
    Python's sorted() do: capitals before small letters. Always true on SQLite."""
    if connection.vendor != "postgresql":
        return True
    with connection.cursor() as cursor:
        cursor.execute("SELECT 'B' < 'a' AND 'Z' < 'a' AND 'De' < 'de'")
        return bool(cursor.fetchone()[0])


@register(Tags.database)
def text_sorts_as_on_sqlite(app_configs, databases=None, **kwargs):
    """A warning (migrate and `check --database` run it) when a PostgreSQL database is not in
    "C" order: lists sorted by name — the pay register, reports, people — would then come out
    in another order than on SQLite, and a register could change order when it is finalized."""
    return [
        Warning(
            f'The "{alias}" PostgreSQL database does not sort text in "C" order, so names '
            "sort differently from SQLite.",
            hint="Create both databases with LC_COLLATE 'C' (for example: CREATE DATABASE … "
            "TEMPLATE template0 LC_COLLATE 'C' LC_CTYPE 'C'). See docs/architecture.md.",
            id="directory.W002",
        )
        for alias in databases or []
        if not sorts_like_sqlite(connections[alias])
    ]
