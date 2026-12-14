# Change 17 (D-207): pay moves to the payroll database. This removes the old pay table from the
# MAIN database (compensation 0002 makes the new one in the payroll database).
#
# It refuses while that table still holds pay: nothing is copied across, and no pay is thrown
# away. Real pay exists nowhere yet; a database with demo pay starts over with empty databases
# (docs/runbooks/docker.md, "Start over"). Runs on the main database only (directory app).

from django.core.management.base import CommandError
from django.db import migrations

OLD_TABLE = "directory_payrecord"


def drop_old_pay_table(apps, schema_editor):
    connection = schema_editor.connection
    if OLD_TABLE not in connection.introspection.table_names():
        return
    old = apps.get_model("compensation", "PayRecord")  # its shape before Change 17
    count = old.objects.using(connection.alias).count()
    if count:
        raise CommandError(
            f"The main database still holds {count} pay record(s). Since Change 17 pay lives in "
            "the payroll database, and this migration doesn't move it. Demo data: start over "
            "with empty databases (docker compose down --volumes). Real pay: stop and ask the "
            "team that owns the app (D-207)."
        )
    schema_editor.delete_model(old)


class Migration(migrations.Migration):
    dependencies = [
        ("directory", "0005_account_links"),
        ("compensation", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(drop_old_pay_table, migrations.RunPython.noop, elidable=False),
    ]
