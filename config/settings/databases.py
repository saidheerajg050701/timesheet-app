"""Which two databases the app uses: always two PostgreSQL databases (D-206), each with an
owner login and an app login (D-208).

- DATABASE_URL / PAYROLL_DATABASE_URL: the APP logins, which the app runs with (rows only);
- DATABASE_OWNER_URL / PAYROLL_DATABASE_OWNER_URL: the OWNERS, which build the tables. They are
  used only when TIMESHEET_DB_LOGIN=owner: `tasks.py migrate` (make migrate), backups and the
  tests (config/settings/test.py).

With none of the four set (your own computer) the app uses the databases of docker.env.example
in the Docker `db` container, published on 127.0.0.1:TIMESHEET_DB_PORT (5433): `make run`,
`make test` and the other tasks start that container by themselves. Production settings refuse
that default.
"""

from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

NAMES = {  # alias: (app login's address, owner's address)
    "default": ("DATABASE_URL", "DATABASE_OWNER_URL"),
    "payroll": ("PAYROLL_DATABASE_URL", "PAYROLL_DATABASE_OWNER_URL"),
}
LOGINS = ("app", "owner")
DEFAULT_PORT = 5433  # 5432 is often taken by a PostgreSQL of your own


def example_addresses(port):
    """docker.env.example's four addresses, seen from this computer (local development only: the
    passwords are public)."""
    at = f"127.0.0.1:{port}"
    return {
        "DATABASE_URL": f"postgres://timesheet_app:local-development-only-app@{at}/timesheet",
        "DATABASE_OWNER_URL": (
            f"postgres://timesheet_owner:local-development-only-owner@{at}/timesheet"
        ),
        "PAYROLL_DATABASE_URL": (
            f"postgres://timesheet_payroll_app:local-development-only-payroll-app@{at}"
            "/timesheet_payroll"
        ),
        "PAYROLL_DATABASE_OWNER_URL": (
            f"postgres://timesheet_payroll_owner:local-development-only-payroll-owner@{at}"
            "/timesheet_payroll"
        ),
    }


def addresses(env):
    """{name: address} of the four, and whether they are docker.env.example's."""
    given = {name: env.str(name, default="") for pair in NAMES.values() for name in pair}
    if not any(given.values()):
        return example_addresses(env.int("TIMESHEET_DB_PORT", default=DEFAULT_PORT)), True
    if not (given["DATABASE_URL"] and given["PAYROLL_DATABASE_URL"]):
        raise ImproperlyConfigured(
            "Set both DATABASE_URL and PAYROLL_DATABASE_URL (the app logins of the two "
            "PostgreSQL databases), or none of the database addresses on your own computer."
        )
    if bool(given["DATABASE_OWNER_URL"]) != bool(given["PAYROLL_DATABASE_OWNER_URL"]):
        raise ImproperlyConfigured(
            "Set both DATABASE_OWNER_URL and PAYROLL_DATABASE_OWNER_URL, or neither."
        )
    for app_name, owner_name in NAMES.values():  # before Change 17: one login builds and works
        given[owner_name] = given[owner_name] or given[app_name]
    if database_name(given["DATABASE_URL"]) == database_name(given["PAYROLL_DATABASE_URL"]):
        raise ImproperlyConfigured(
            "DATABASE_URL and PAYROLL_DATABASE_URL name the same database. Payroll and pay "
            "live in a database of their own (D-15, D-207): give it its own name."
        )
    return given, False


def database_name(address):
    return urlsplit(address).path.lstrip("/")


def user_of(address):
    return urlsplit(address).username or ""


def two_databases(env, login=None):
    """(DATABASES, {alias: app login's user}, {alias: owner's user}, from_example) for the
    settings. `login` is "app" or "owner"; by default TIMESHEET_DB_LOGIN, else "app"."""
    login = login or env.str("TIMESHEET_DB_LOGIN", default="app")
    if login not in LOGINS:
        raise ImproperlyConfigured(f"TIMESHEET_DB_LOGIN must be one of {', '.join(LOGINS)}.")
    found, from_example = addresses(env)
    databases, app_users, owners = {}, {}, {}
    for alias, (app_name, owner_name) in NAMES.items():
        chosen = found[app_name if login == "app" else owner_name]
        databases[alias] = env.db_url_config(chosen)
        if "postgresql" not in databases[alias]["ENGINE"]:
            raise ImproperlyConfigured(f"{app_name} must be a PostgreSQL address (D-206).")
        app_users[alias], owners[alias] = user_of(found[app_name]), user_of(found[owner_name])
    return databases, app_users, owners, from_example
