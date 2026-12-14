# Change 19 (D-215): a third kind of one-time link, "Create your login". Choices only: no SQL.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('directory', '0007_import_matching'),
    ]

    operations = [
        migrations.AlterField(
            model_name='accountlink',
            name='kind',
            field=models.CharField(choices=[('INVITATION', 'Invitation'), ('RESET', 'Password reset'), ('LOGIN', 'Create your login')], max_length=20),
        ),
    ]
