"""send_timesheet_reminders [--dry-run] [--now "YYYY-MM-DD HH:MM"] [--scheduled]: the Friday
reminder (D-175). The launchd schedule (scripts/launchd/com.timesheet.reminders.plist) runs it
with --scheduled every Friday at REMINDER_TIME."""

from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.notifications.services import messages
from apps.notifications.services.reminders import send_reminders, window
from apps.notifications.services.send import ALREADY_SENT, FAILED, SENT, SKIPPED
from apps.timesheets.services.calendar import company_tz


def company_time(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=company_tz())
    except ValueError:
        raise CommandError(f'--now must look like "2026-11-06 09:00", not {text!r}.') from None


class Command(BaseCommand):
    help = (
        "Email this week's timesheet reminder to everyone who hasn't submitted yet "
        "(REMINDER_AUDIENCE). Each person gets it at most once per week."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run", action="store_true", help="List who would get it; send nothing."
        )
        parser.add_argument(
            "--now", type=company_time, help='Pretend it is this company time, "YYYY-MM-DD HH:MM".'
        )
        parser.add_argument(
            "--scheduled",
            action="store_true",
            help="Only from Friday REMINDER_TIME until the Saturday 12:00 deadline (launchd).",
        )

    def handle(self, *args, **options):
        now = options["now"] or timezone.now()
        run = send_reminders(
            now,
            dry_run=options["dry_run"],
            scheduled=options["scheduled"],
            system_actor="notifications",
        )
        opens, closes = window(run.week_start)
        self.stdout.write(
            f"Week of {messages.week_range(run.week_start)} — deadline {messages.moment(closes)}; "
            f"audience: {run.audience}."
        )
        if run.outside_window:
            self.stdout.write(
                f"Not sent: the scheduled reminder goes out from {messages.moment(opens)} until "
                "the deadline."
            )
            return
        if run.off:
            self.stdout.write(
                self.style.WARNING(
                    "Notifications are off (NOTIFICATIONS_ENABLED=False in .env): nothing sent. "
                    "Use --dry-run to see who would get the reminder."
                )
            )
            return
        for c in run.people:
            person, expected = c.employee, messages.hours(c.state.expected_minutes)
            self.stdout.write(
                f"  {c.outcome:<12} {person.first_name} {person.last_name} <{person.email}> "
                f"({c.status_label}, {c.entered_hours} of {expected})"
            )
        if run.dry_run:
            self.stdout.write(f"Dry run: {len(run.people)} person(s); nothing sent or recorded.")
            return
        summary = (
            f"Sent {run.count(SENT)}, skipped {run.count(SKIPPED)}, failed {run.count(FAILED)}, "
            f"already sent {run.count(ALREADY_SENT)}."
        )
        style = self.style.WARNING if run.count(FAILED) else self.style.SUCCESS
        self.stdout.write(style(summary))
