# Change 22 (D-232): the upload history of Admin → Data uploads — one row per uploaded file, with
# its counts and, for a set number of days, the file itself. A new table only.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("directory", "0008_login_links"),
    ]

    operations = [
        migrations.CreateModel(
            name="DataUpload",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("kind", models.CharField(max_length=20)),
                ("file_name", models.CharField(max_length=200)),
                ("uploaded_at", models.DateTimeField(db_index=True)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("CHECKED", "Checked, not imported"),
                            ("IMPORTED", "Imported"),
                            ("REFUSED", "Refused"),
                        ],
                        default="CHECKED",
                        max_length=10,
                    ),
                ),
                ("added", models.PositiveIntegerField(default=0)),
                ("updated", models.PositiveIntegerField(default=0)),
                ("unchanged", models.PositiveIntegerField(default=0)),
                ("ended", models.PositiveIntegerField(default=0)),
                ("refused", models.PositiveIntegerField(default=0)),
                ("summary", models.CharField(blank=True, max_length=300)),
                ("warnings", models.JSONField(default=list)),
                ("checked", models.BooleanField(default=False)),
                ("file", models.BinaryField(blank=True, null=True)),
                ("file_size", models.PositiveIntegerField(default=0)),
                ("file_removed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "uploaded_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="directory.employee",
                    ),
                ),
            ],
            options={
                "ordering": ("-uploaded_at", "-pk"),
            },
        ),
    ]
