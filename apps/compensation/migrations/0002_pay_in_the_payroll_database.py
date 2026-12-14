# Change 17 (D-207): pay lives in the payroll database, behind the payroll logins. The people
# are kept by number (employee_id, created_by_id), as payroll records do: there are no links
# between the two databases. The router puts this table in the payroll database only; the old
# table in the main database is removed by directory 0006, which refuses while it holds pay.

import decimal

import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("compensation", "0001_initial"),
        ("directory", "0006_pay_leaves_the_main_database"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.RemoveField(model_name="payrecord", name="employee"),
                migrations.RemoveField(model_name="payrecord", name="created_by"),
                migrations.AddField(
                    model_name="payrecord",
                    name="employee_id",
                    field=models.PositiveIntegerField(db_index=True, default=0),
                    preserve_default=False,
                ),
                migrations.AddField(
                    model_name="payrecord",
                    name="created_by_id",
                    field=models.PositiveIntegerField(blank=True, null=True),
                ),
                migrations.AlterModelTable(name="payrecord", table="compensation_payrecord"),
            ],
            database_operations=[
                migrations.CreateModel(
                    name="PayRecord",
                    fields=[
                        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                        ("employee_id", models.PositiveIntegerField(db_index=True)),
                        ("pay_type", models.CharField(choices=[("SALARIED", "Salaried"), ("HOURLY", "Hourly")], max_length=10)),
                        ("annual_salary", models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True)),
                        ("hourly_rate", models.DecimalField(decimal_places=2, max_digits=9, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0.01"))])),
                        ("effective_from", models.DateField()),
                        ("created_at", models.DateTimeField(auto_now_add=True)),
                        ("created_by_id", models.PositiveIntegerField(blank=True, null=True)),
                        ("system_actor", models.CharField(blank=True, max_length=40)),
                    ],
                    options={
                        "db_table": "compensation_payrecord",
                        "ordering": ("employee_id", "effective_from", "pk"),
                        "constraints": [
                            models.CheckConstraint(condition=models.Q(("hourly_rate__gt", 0)), name="pay_rate_positive"),
                            models.CheckConstraint(condition=models.Q(models.Q(("annual_salary__gt", 0), ("pay_type", "SALARIED")), models.Q(("annual_salary__isnull", True), ("pay_type", "HOURLY")), _connector="OR"), name="pay_salary_only_when_salaried"),
                        ],
                    },
                ),
            ],
        ),
    ]
