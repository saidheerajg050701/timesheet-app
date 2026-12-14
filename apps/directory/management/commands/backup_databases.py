"""Back up both databases together into backups/postgres/<date-time>/ (Change 17, D-209).

    make backup        (tasks.py backup: starts the Docker database if needed, runs this as the
                       owners)

The files hold salaries, rates and everything else: keep them encrypted and off this computer.
"""

from django.core.management.base import BaseCommand, CommandError

from apps.directory.services.backups import BackupRefused, back_up, shown


class Command(BaseCommand):
    help = "Back up the main and the payroll database together (pg_dump)."

    def add_arguments(self, parser):
        parser.add_argument("--dir", help="where the backup folder goes (default backups/postgres)")

    def handle(self, *args, **options):
        try:
            folder = back_up(options["dir"])
        except BackupRefused as refused:
            raise CommandError(str(refused)) from None
        self.stdout.write(f"Both databases backed up to {shown(folder)}")
        self.stdout.write("It holds salaries and rates: keep it encrypted, off this computer.")
