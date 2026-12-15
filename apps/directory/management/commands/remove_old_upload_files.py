"""remove_old_upload_files: remove the uploaded files kept longer than UPLOAD_FILES_KEEP_DAYS
days (Change 22, D-232). Admin → Data uploads does the same whenever it is opened and after every
upload, so this is only for a scheduler the company may add later; audited like the page's."""

from django.core.management.base import BaseCommand

from apps.directory.services.upload_history import remove_expired


class Command(BaseCommand):
    help = "Remove the uploaded files kept longer than UPLOAD_FILES_KEEP_DAYS days (audited)."

    def handle(self, *args, **options):
        removed = remove_expired()
        self.stdout.write(f"Removed {removed} kept upload file{'' if removed == 1 else 's'}.")
