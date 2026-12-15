"""import_employees <file>: create or update employees from a CSV or Excel file (B.7, D-203).

The same columns and checks as Admin → Data uploads (docs/runbooks/real-data-import.md), without
the rules that need an acting admin. Also how the first admin gets into an empty app.
"""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.directory.services.importer import COLUMNS, import_employees
from apps.directory.services.uploads import ImportRefused, read_file
from apps.notifications.services.switch import suppressed


class Command(BaseCommand):
    help = "Create or update employees from a CSV or Excel file (matched by employee_code)."

    def add_arguments(self, parser):
        parser.add_argument("csv_path", type=Path)

    def handle(self, *args, **options):
        path = options["csv_path"]
        if not path.is_file():
            raise CommandError(f"File not found: {path}")
        try:
            table = read_file(path.name, path.read_bytes(), COLUMNS)
            with suppressed():  # never emails anyone (D-175)
                result = import_employees(
                    table.rows, columns=table.columns, system_actor="import_employees"
                )
        except ImportRefused as exc:
            for error in exc.errors:
                self.stderr.write(error)
            raise CommandError(f"Nothing imported: {len(exc.errors)} error(s) in {path}.") from None
        if table.ignored:
            self.stdout.write(f"Columns ignored: {', '.join(table.ignored)}")
        self.stdout.write(
            self.style.SUCCESS(
                f"Imported {path}: {result.created} created, {result.updated} updated, "
                f"{result.unchanged} unchanged, {result.teams_created} new team(s)."
            )
        )
