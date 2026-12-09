"""Which two databases the app uses (Refactor R4b, D-188): the two SQLite files by default, or
two PostgreSQL databases when both addresses are set in the environment."""

from django.core.exceptions import ImproperlyConfigured


def two_databases(env, base_dir):
    """DATABASES for base.py. `env` is the django-environ reader, `base_dir` the project folder.

    - neither DATABASE_URL nor PAYROLL_DATABASE_URL: db.sqlite3 and payroll.sqlite3, as always;
    - both: the two databases they name (PostgreSQL);
    - only one: refused — the main and the payroll data must never end up on different kinds
      of database by accident.
    """
    main = env.str("DATABASE_URL", default="")
    payroll = env.str("PAYROLL_DATABASE_URL", default="")
    if bool(main) != bool(payroll):
        raise ImproperlyConfigured(
            "Set both DATABASE_URL and PAYROLL_DATABASE_URL (two PostgreSQL databases), or "
            "neither (the two SQLite files db.sqlite3 and payroll.sqlite3)."
        )
    if not main:
        return {
            "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": base_dir / "db.sqlite3"},
            "payroll": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": base_dir / "payroll.sqlite3",
            },
        }
    if main == payroll:
        raise ImproperlyConfigured(
            "DATABASE_URL and PAYROLL_DATABASE_URL name the same database. Payroll records "
            "live in a database of their own (D-15): give it its own name."
        )
    return {"default": env.db("DATABASE_URL"), "payroll": env.db("PAYROLL_DATABASE_URL")}
