"""Put both databases back from one backup folder (Change 17, D-209).

    make restore BACKUP=backups/postgres/<date-time>     (tasks.py restore <folder>)

Refuses unless the folder holds both databases, unchanged. Takes a safety backup first, then
replaces each database in one transaction; if the second fails, both are put back as they were.
Afterwards it migrates (the app login's rights, and any newer tables).
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.directory.services.backups import BackupRefused, check_backup, restore, shown

CONFIRM = "restore"


class Command(BaseCommand):
    help = "Restore the main and the payroll database together from one backup folder."

    def add_arguments(self, parser):
        parser.add_argument(
            "folder", help="a backup folder, e.g. backups/postgres/2026-12-14_103000"
        )
        parser.add_argument("--yes", action="store_true", help="don't ask (scripts and tests)")
        parser.add_argument("--safety-dir", help="where the safety backup goes")

    def handle(self, *args, **options):
        try:
            made = check_backup(options["folder"])["made"]
            if not options["yes"]:
                self.stdout.write(
                    f"This replaces BOTH databases with the backup made {made}. Everything "
                    "written since is lost (a safety backup is taken first)."
                )
                if input(f'Type "{CONFIRM}" to go on: ').strip() != CONFIRM:
                    raise CommandError("Nothing was restored.")
            safety = restore(options["folder"], safety_folder=options["safety_dir"])
        except BackupRefused as refused:
            raise CommandError(str(refused)) from None
        for database in ("default", "payroll"):
            call_command("migrate", database=database, verbosity=0)
        self.stdout.write(f"Both databases restored from {shown(options['folder'])}.")
        self.stdout.write(f"The safety backup taken before: {shown(safety)}")
