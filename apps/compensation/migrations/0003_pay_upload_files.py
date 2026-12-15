# Change 22 (D-232): an uploaded pay file, kept for a set number of days next to the pay records
# in the payroll database (D-207). A new table only.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("compensation", "0002_pay_in_the_payroll_database"),
    ]

    operations = [
        migrations.CreateModel(
            name="PayUploadFile",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("upload_number", models.PositiveIntegerField(unique=True)),
                ("data", models.BinaryField()),
                ("created_at", models.DateTimeField()),
            ],
        ),
    ]
