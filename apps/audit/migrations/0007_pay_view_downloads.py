# Change 22 (D-231, D-232): two new kinds of "who viewed pay" row — the pay download and a kept
# pay file. Choices only: no SQL.

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("audit", "0006_audit_rows_are_only_added"),
    ]

    operations = [
        migrations.AlterField(
            model_name="payview",
            name="what",
            field=models.CharField(
                choices=[
                    ("EMPLOYEE", "Employee page (shows the current pay)"),
                    ("PAY", "Pay history of an employee"),
                    ("AUDIT", "Audit row of a pay change"),
                    ("PAY_EXPORT", "Pay CSV export (everyone)"),
                    ("PAY_IMPORT", "Pay import preview"),
                    ("BUDGET", "Project budget"),
                    ("BUDGET_XLSX", "Project budget – Excel"),
                    ("BUDGET_CSV", "Project budget – CSV"),
                    ("REGISTER", "Payroll register"),
                    ("REGISTER_CSV", "Payroll register – CSV"),
                    ("DETAIL_CSV", "Payroll register – detail CSV"),
                    ("REGISTERS_CSV", "All payroll registers – CSV"),
                    ("BATCH_CSV", "Payroll export batch – CSV"),
                    ("PENDING_CSV", "Payroll pending approvals – CSV"),
                    ("RECORDS", "Payroll week records in the Admin"),
                    ("PAY_XLSX", "Pay – Excel download (everyone)"),
                    ("PAY_UPLOAD", "A kept pay upload file"),
                ],
                max_length=20,
            ),
        ),
    ]
