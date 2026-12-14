# Change 17 (D-208): an audit row is only ever added. Its time is written with it (no later
# update), and deleting a change request can't empty the link on its rows. No SQL: both are
# Django-side settings.

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('audit', '0005_pay_views'),
        ('timesheets', '0010_move_projects'),
    ]

    operations = [
        migrations.AlterField(
            model_name='auditlog',
            name='change_request',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to='timesheets.changerequest'),
        ),
        migrations.AlterField(
            model_name='auditlog',
            name='created_at',
            field=models.DateTimeField(default=django.utils.timezone.now, editable=False),
        ),
    ]
