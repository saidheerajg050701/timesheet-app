"""The email set-up files: the launchd schedule, .env.example and the Makefile (D-175)."""

import plistlib
from pathlib import Path

from django.conf import settings

ROOT = Path(settings.BASE_DIR)
PLIST = ROOT / "scripts/launchd/com.timesheet.reminders.plist"


def test_reminder_schedule_and_example_settings():
    """T-294: the launchd file runs `send_timesheet_reminders --scheduled` through uv in
    ~/Documents/timesheet-app every Friday at 09:00 (the default REMINDER_TIME) and logs to
    ~/Library/Logs; .env.example lists every email setting with the safe defaults
    (notifications off, the Terminal, Mailpit's address, no external mail); the Makefile has
    reminders-dry-run and reminders (D-175)."""
    job = plistlib.loads(PLIST.read_bytes())
    assert job["Label"] == "com.timesheet.reminders"
    assert job["StartCalendarInterval"] == {"Weekday": 5, "Hour": 9, "Minute": 0}
    shell, flag, command = job["ProgramArguments"]
    assert (shell, flag) == ("/bin/zsh", "-lc")
    assert command.startswith('cd "$HOME/Documents/timesheet-app" && uv run python manage.py ')
    assert "send_timesheet_reminders --scheduled" in command
    assert '>> "$HOME/Library/Logs/timesheet-reminders.log" 2>&1' in command
    assert job["RunAtLoad"] is False

    example = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    assert {
        key: example[key]
        for key in (
            "NOTIFICATIONS_ENABLED",
            "EMAIL_BACKEND",
            "EMAIL_HOST",
            "EMAIL_PORT",
            "EMAIL_TIMEOUT",
            "EMAIL_ALLOW_EXTERNAL",
            "DEFAULT_FROM_EMAIL",
            "SITE_URL",
            "REMINDER_TIME",
            "REMINDER_AUDIENCE",
        )
    } == {
        "NOTIFICATIONS_ENABLED": "False",
        "EMAIL_BACKEND": "django.core.mail.backends.console.EmailBackend",
        "EMAIL_HOST": "localhost",
        "EMAIL_PORT": "1025",
        "EMAIL_TIMEOUT": "5",
        "EMAIL_ALLOW_EXTERNAL": "False",
        "DEFAULT_FROM_EMAIL": "timesheets@yourcompany.com",
        "SITE_URL": "http://127.0.0.1:8000",
        "REMINDER_TIME": "09:00",
        "REMINDER_AUDIENCE": "unsubmitted",
    }

    makefile = (ROOT / "Makefile").read_text()
    assert "reminders-dry-run:" in makefile and "send_timesheet_reminders --dry-run" in makefile
    assert "\nreminders:" in makefile
