# Change 20 (D-217): projects carry the company's own codes. Every code is kept as it is; the
# app's numbers (I-001 = 1, D-155) are dropped. A code may now be empty ("Code pending"), and
# a project remembers who added it, HR's review and a merge (D-218, D-219).
#
# Undoing it gives every project a number again (its I-number when free, else the next one)
# and a Code pending project the I-code of that number.

import re

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


def numbers_back(apps, schema_editor):
    """Only when undoing: number every project again; Code pending gets "I-" + number."""
    Project = apps.get_model("projects", "Project")
    taken, later = set(), []
    for project in Project.objects.order_by("pk"):
        found = re.fullmatch(r"I-(\d+)", project.code or "")
        number = int(found[1]) if found else None
        if number and number not in taken:
            project.number = number
            taken.add(number)
            project.save(update_fields=["number"])
        else:
            later.append(project)
    for project in later:
        project.number = max(taken, default=0) + 1
        taken.add(project.number)
        if not project.code:
            project.code = f"I-{project.number:03d}"
        project.save(update_fields=["number", "code"])


class Migration(migrations.Migration):
    dependencies = [
        ("directory", "0008_login_links"),
        ("projects", "0001_initial"),
    ]

    operations = [
        migrations.AlterField(
            model_name="project",
            name="code",
            field=models.CharField(blank=True, max_length=20, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="project",
            name="description",
            field=models.TextField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="project",
            name="added_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="projects_added",
                to="directory.employee",
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="added_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="project",
            name="reviewed_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="directory.employee",
            ),
        ),
        migrations.AddField(
            model_name="project",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="project",
            name="merged_into",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="merged_from",
                to="projects.project",
            ),
        ),
        migrations.AddConstraint(
            model_name="project",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__isnull", True))
                | models.Q(
                    ("code", django.db.models.functions.text.Upper("code")),
                    models.Q(("code", ""), _negated=True),
                    models.Q(("code__contains", " "), _negated=True),
                ),
                name="project_code_normalized",
            ),
        ),
        migrations.AlterField(
            model_name="project",
            name="number",
            field=models.PositiveIntegerField(null=True, unique=True),
        ),
        migrations.RunPython(migrations.RunPython.noop, numbers_back),
        migrations.RemoveField(model_name="project", name="number"),
        migrations.AlterModelOptions(
            name="project",
            options={
                "ordering": (
                    models.OrderBy(models.F("code"), nulls_last=True),
                    "name",
                    "pk",
                )
            },
        ),
    ]
