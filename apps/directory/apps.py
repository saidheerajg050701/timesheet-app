from django.apps import AppConfig


class DirectoryConfig(AppConfig):
    name = "apps.directory"
    label = "directory"  # unchanged: tables, migrations and audit names stay the same (D-174)

    def ready(self):
        from django.db.models.signals import post_migrate

        from apps.directory import checks  # noqa: F401 — registers the secret-key check (D-145)
        from apps.directory.services.db_logins import after_migrate

        # After every migrate: the app login's rights in that database (D-208).
        post_migrate.connect(after_migrate, sender=self, dispatch_uid="db_logins")
