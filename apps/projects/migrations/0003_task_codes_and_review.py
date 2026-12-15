# Change 21 (D-223–D-225): tasks carry the company's own codes, like projects (Change 20).
# Every code is kept; it is written in capitals without spaces first (as codes.normalize does).
# A code may now be empty ("Code pending"); a task remembers who added it, on which project,
# HR's review and a merge; "standard" marks the tasks every new project starts with — every
# task there is today.
#
# Undoing it works while every task has a code.

import django.db.models.deletion
import django.db.models.functions.text
from django.db import migrations, models


def normalize_codes(apps, schema_editor):
    """" dev " → "DEV". Stops, changing nothing, when two codes would become one."""
    Task = apps.get_model("projects", "Task")
    seen = {}
    changes = []
    for task in Task.objects.order_by("pk"):
        code = "".join((task.code or "").split()).upper()
        if code in seen:
            raise RuntimeError(
                f'Tasks "{seen[code]}" and "{task.code}" would both get the code {code}. '
                "Change one of them in Admin → Tasks, then migrate again."
            )
        seen[code] = task.code
        if code != task.code:
            changes.append((task, code))
    for task, code in changes:
        task.code = code
        task.save(update_fields=["code"])


def codes_back(apps, schema_editor):
    """Only when undoing: every task needs a code again."""
    Task = apps.get_model("projects", "Task")
    if pending := list(Task.objects.filter(code__isnull=True).values_list("name", flat=True)):
        raise RuntimeError(
            f"These tasks have no code yet: {', '.join(pending)}. Give them one in Admin → "
            "Tasks before undoing this migration."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("directory", "0008_login_links"),
        ("projects", "0002_company_codes"),
    ]

    operations = [
        migrations.RunPython(normalize_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="task",
            name="code",
            field=models.CharField(blank=True, max_length=10, null=True, unique=True),
        ),
        migrations.RunPython(migrations.RunPython.noop, codes_back),
        migrations.AlterField(
            model_name="task",
            name="description",
            field=models.TextField(blank=True, max_length=500),
        ),
        migrations.AddField(
            model_name="task",
            name="standard",
            field=models.BooleanField(
                default=True, help_text="Every new project starts with the standard tasks."
            ),
        ),
        migrations.AddField(
            model_name="task",
            name="added_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tasks_added",
                to="directory.employee",
            ),
        ),
        migrations.AddField(
            model_name="task",
            name="added_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="task",
            name="added_on",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="tasks_added_here",
                to="projects.project",
            ),
        ),
        migrations.AddField(
            model_name="task",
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
            model_name="task",
            name="reviewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="task",
            name="merged_into",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="merged_from",
                to="projects.task",
            ),
        ),
        migrations.AddConstraint(
            model_name="task",
            constraint=models.CheckConstraint(
                condition=models.Q(("code__isnull", True))
                | models.Q(
                    ("code", django.db.models.functions.text.Upper("code")),
                    models.Q(("code", ""), _negated=True),
                    models.Q(("code__contains", " "), _negated=True),
                ),
                name="task_code_normalized",
            ),
        ),
        migrations.AlterModelOptions(
            name="task",
            options={
                "ordering": (
                    "sort_order",
                    models.OrderBy(models.F("code"), nulls_last=True),
                    "name",
                    "pk",
                )
            },
        ),
    ]
