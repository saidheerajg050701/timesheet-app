"""`migrate`, refused with the app login (Change 17, D-208): only a database's owner may build its
tables. `tasks.py migrate` (make migrate) and the web container run it as the owners."""

from django.conf import settings
from django.core.management.base import CommandError
from django.core.management.commands.migrate import Command as DjangoMigrate

from apps.directory.services.db_logins import separate_logins


class Command(DjangoMigrate):
    def handle(self, *args, **options):
        alias = options["database"]
        user = settings.DATABASES[alias].get("USER")
        looking = options.get("check_unapplied") or options.get("plan")  # read-only (D-214)
        if separate_logins(alias) and user == settings.DATABASE_APP_USERS[alias] and not looking:
            raise CommandError(
                "Migrations need the database's owner login, not the app login: run "
                "`make migrate` (or `python tasks.py migrate`), which uses "
                "DATABASE_OWNER_URL and PAYROLL_DATABASE_OWNER_URL."
            )
        return super().handle(*args, **options)
