# Change 20 (D-218): one new kind of email, "New project added" (to HR admins). Choices only:
# no SQL.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('notifications', '0003_login_emails'),
    ]

    operations = [
        migrations.AlterField(
            model_name='emaillog',
            name='kind',
            field=models.CharField(choices=[('REMINDER', 'Friday reminder'), ('SUBMITTED', 'Week submitted'), ('TEAM_SUBMITTED', 'Team member submitted'), ('RESUBMITTED', 'Edited and resubmitted'), ('APPROVED', 'Pay period approved'), ('REJECTED', 'Pay period rejected'), ('UNLOCKED', 'Week unlocked'), ('CHANGE_REQUEST', 'Change request raised'), ('EDITED', 'Edited by the manager'), ('INVITATION', 'Invitation to sign up'), ('RESET', 'Password reset link'), ('LOGIN_LINK', 'Create your login link'), ('HAS_LOGIN', 'You already have a login'), ('ROLE_LOGIN', 'New login with a role'), ('PROJECT_ADDED', 'New project added')], max_length=20),
        ),
    ]
