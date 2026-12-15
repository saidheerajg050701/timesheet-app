"""Visual review (Change 1, D-105): screenshots of the main pages, not part of test_all.sh.

    SCREENSHOTS_DIR=/some/folder/outside/the/repo \\
        uv run pytest scripts/visual_review --browser-channel chrome

Starts a live test server on the TEST databases, builds the demo company there with
seed_demo (fixed clock: Wed Oct 21 2026, 10:00), logs in as an employee, a manager, payroll
and HR, and saves full-page screenshots at a laptop and a phone width, each in the light and
the dark theme (Change 14, D-176): <theme>-<size>-<who>-<page>.png. It never touches the
real databases. SCREENSHOT_ONLY=dashboard,approvals limits it to some pages.
"""

import os
from datetime import date, datetime, time
from io import StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core.management import call_command
from django.urls import reverse

from apps.directory.models import Employee
from apps.projects.models import Project, Task
from apps.timesheets.models import ChangeRequest, TimeEntry, Timesheet

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")  # Playwright's sync API (D-94)

PASSWORD = "Visual-Review-Pass-2026"
NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))
PERIOD = date(2026, 9, 27)  # most recent completed period: still pending in the demo data
PAID_PERIOD = date(2026, 9, 13)  # approved and published, its register not finalized yet
SIZES = {"desktop": {"width": 1440, "height": 900}, "narrow": {"width": 390, "height": 844}}
THEMES = ("light", "dark")  # the browser's system setting; the app follows it (D-176)
# Pictures show things where they end up, never half-way through a transition (D-180): a
# full-page picture resizes the window, which would catch the sidebar mid-glide.
DONE = "disabled"
TEMPLATE = Path(__file__).parents[2] / "data/import-templates/employees.csv"  # made-up people
OUT = os.environ.get("SCREENSHOTS_DIR")
ONLY = {name for name in os.environ.get("SCREENSHOT_ONLY", "").split(",") if name}
# Can the page itself be scrolled sideways? Wide tables must scroll inside their own box.
OVERFLOW_JS = """() => {
  window.scrollTo(100000, window.scrollY);
  const scrolled = window.scrollX;
  window.scrollTo(0, window.scrollY);
  return scrolled;
}"""


def pages():
    """(who, file name, url) for every screenshot; who=None is a visitor."""
    dev1_week = reverse("timesheet_week", args=[date(2026, 10, 18)])
    past_week = reverse("timesheet_week", args=[date(2026, 10, 4)])
    approval = reverse("approval_detail", args=[PERIOD, "EMP-0004"])
    dev1_pk = Employee.objects.get(employee_code="EMP-0004").pk
    open_request = ChangeRequest.objects.filter(status="OPEN").first()
    added = Project.objects.get(code__isnull=True)  # added by an employee (Change 20, D-218)
    merge = reverse("admin:projects_project_merge", args=[added.pk])
    into = Project.objects.get(code="I-8027").pk
    added_task = Task.objects.get(standard=False)  # added by an employee (Change 21, D-224)
    task_merge = reverse("admin:projects_task_merge", args=[added_task.pk])
    return [
        (None, "login", reverse("login")),
        (None, "signup", reverse("signup")),  # without an invitation (Change 16)
        (None, "forgot-password", reverse("forgot_password")),
        ("dev1", "dashboard", reverse("home")),
        ("dev1", "timesheets", reverse("timesheets")),
        ("dev1", "week-current", dev1_week),
        ("dev1", "week-current-dialog", dev1_week),  # a cell's time slots, open
        ("dev1", "week-current-saved", dev1_week),  # after a change: "Saved at …" (D-181)
        ("dev1", "week-current-shortcuts", dev1_week),  # the "?" dialog (D-182)
        ("dev1", "week-current-ending", dev1_week),  # "Are you still there?" (D-200)
        ("dev1", "week-current-kept", dev1_week),  # hours offered back (D-200)
        ("dev1", "week-current-add-project", dev1_week),  # "Add project with code …" (D-218)
        ("dev1", "week-current-add-task", dev1_week),  # "Add task with code …" (D-224)
        ("eng.manager", "dashboard-palette", reverse("home")),  # Ctrl/⌘+K, "an" typed (D-185)
        ("dev1", "week-submitted", past_week),
        ("dev1", "requests", reverse("requests")),
        ("dev1", "project-hours", reverse("project_hours")),
        ("dev1", "profile", reverse("profile")),
        ("dev1", "403", reverse("team")),
        ("dev1", "404", "/no-such-page/"),
        ("eng.manager", "dashboard", reverse("home")),
        ("eng.manager", "team", reverse("team")),
        ("eng.manager", "team-member", reverse("team_member", args=["EMP-0004"])),
        ("eng.manager", "approvals", f"{reverse('approvals')}?period={PERIOD.isoformat()}"),
        ("eng.manager", "approval-detail", approval),
        ("eng.manager", "edit-directly", reverse("request_edit", args=[open_request.pk])),
        ("eng.manager", "change-requests", reverse("request_inbox")),
        ("eng.manager", "request-detail", reverse("request_detail", args=[open_request.pk])),
        ("eng.manager", "project-hours", f"{reverse('project_hours')}?period=12w"),
        ("eng.manager", "project-budget", f"{reverse('project_budget')}?period=12w"),
        ("payroll", "payroll", reverse("payroll")),  # the pay periods (Change 8)
        ("payroll", "register-ready", reverse("payroll_period", args=[PAID_PERIOD])),
        ("payroll", "register-open", reverse("payroll_period", args=[PERIOD])),
        ("payroll", "register-paid", reverse("payroll_period", args=[date(2026, 8, 16)])),
        ("payroll", "corrections", reverse("payroll_corrections")),
        ("payroll", "pending", reverse("payroll_pending")),  # Change 9
        ("hr", "dashboard", reverse("home")),
        ("hr", "team", reverse("team")),
        ("hr", "project-hours", f"{reverse('project_hours')}?period=12w&group=manager"),
        ("hr", "project-budget", f"{reverse('project_budget')}?period=12w"),
        ("eng.manager", "dashboard-menu", reverse("home")),  # phones: the slide-in menu, open
        ("hr", "styleguide", reverse("styleguide")),
        ("hr", "admin", reverse("admin:index")),
        ("hr", "admin-invite-everyone", reverse("admin:directory_employee_invite_all")),
        ("hr", "admin-data-uploads", reverse("admin:data_uploads")),  # Change 22 (D-228)
        ("hr", "admin-import-employees", reverse("admin:data_upload", args=["employees"])),
        ("hr", "admin-import-preview", reverse("admin:data_upload", args=["employees"])),
        ("hr", "admin-upload-history", reverse("admin:data_upload_history")),  # D-232
        ("hr", "admin-data-uploads-guide", reverse("admin:data_uploads_guide")),  # D-234
        ("hr", "admin-pay-views", reverse("admin:audit_payview_changelist")),
        ("hr", "admin-invitations", reverse("admin:directory_invitation_changelist")),
        ("hr", "admin-employees", reverse("admin:directory_employee_changelist")),
        ("hr", "admin-employee", reverse("admin:directory_employee_change", args=[dev1_pk])),
        ("hr", "admin-projects-to-review", reverse("admin:projects_project_review")),  # D-219
        ("hr", "admin-project-merge", f"{merge}?into={into}"),
        ("hr", "admin-tasks-to-review", reverse("admin:projects_task_review")),  # D-225
        ("hr", "admin-task-merge", f"{task_merge}?into={Task.objects.get(code='DOC').pk}"),
    ]


def draft_week():
    """dev1's current week as a draft with a few slots (the demo leaves it empty, D-27)."""
    dev1 = Employee.objects.get(employee_code="EMP-0004")
    portal, mobile = Project.objects.order_by("code")[:2]
    sheet = Timesheet.objects.create(employee=dev1, week_start=date(2026, 10, 18))
    rows = [
        (19, "PROJECT", portal, time(9), time(12), "Login page"),
        (19, "BREAK", None, time(12), time(12, 30), "Lunch"),
        (19, "PROJECT", portal, time(12, 30), time(15), "Code review"),
        (19, "MEETING", None, time(15), time(15, 30), "Stand-up"),
        (19, "PROJECT", mobile, time(15, 30), time(17), "Push notifications"),
        (20, "PROJECT", portal, time(8, 30), time(12), "Bug fixes"),
        (20, "BREAK", None, time(12), time(12, 45), "Lunch"),
        (20, "PROJECT", mobile, time(12, 45), time(17), "Release prep"),
        (21, "PTO", None, None, None, "Half day off"),
    ]
    for day, category, project, start, end, reason in rows:
        minutes = 240 if start is None else (end.hour - start.hour) * 60 + end.minute - start.minute
        TimeEntry.objects.create(
            timesheet=sheet, work_date=date(2026, 10, day), category=category, project=project,
            start_time=start, end_time=end, minutes=minutes, reason=reason,
        )  # fmt: skip


@pytest.mark.skipif(not OUT, reason="set SCREENSHOTS_DIR to a folder outside the repository")
@pytest.mark.django_db(transaction=True, databases=["default", "payroll"])
def test_screenshots(live_server, browser, settings):
    settings.DEMO_PASSWORD = PASSWORD
    settings.PAY_PERIOD_ANCHOR = date(2026, 1, 4)  # a Sunday, whatever .env says (D-113)
    settings.COMPANY_EMAIL_DOMAIN = "@yourcompany.com"
    out = Path(OUT)
    out.mkdir(parents=True, exist_ok=True)
    with time_machine.travel(NOW, tick=True):
        call_command("seed_demo", stdout=StringIO())
        draft_week()
        for theme in THEMES:
            for size, viewport in SIZES.items():
                shoot(browser, live_server, out, theme, size, viewport)


def shoot(browser, live_server, out, theme, size, viewport):
    contexts = {}
    for who, name, url in pages():
        if ONLY and name not in ONLY:
            continue
        if name.endswith("-menu") and size != "narrow":
            continue
        if who not in contexts:
            context = browser.new_context(
                base_url=live_server.url, viewport=viewport, color_scheme=theme
            )
            context.clock.install(time=NOW)  # the browser's countdowns use the same clock
            page = context.new_page()
            if who:
                page.goto(reverse("login"))
                page.get_by_label("Email").fill(f"{who}@yourcompany.com")
                page.get_by_label("Password").fill(PASSWORD)
                page.get_by_role("button", name="Log in").click()
                page.wait_for_url(lambda u: "/login/" not in u)
            contexts[who] = page
        page = contexts[who]
        response = page.goto(url)
        expected = int(name) if name in ("403", "404") else 200
        assert response.status == expected, (who, name, response.status)
        page.wait_for_load_state("networkidle")
        # every page, the Django Admin included, follows the same theme (D-176, D-178)
        assert page.evaluate("document.documentElement.dataset.bsTheme") == theme
        overflow = page.evaluate(OVERFLOW_JS)
        assert not overflow, (theme, size, who, name)  # tables scroll, the page never does
        path = out / f"{theme}-{size}-{who or 'visitor'}-{name}.png"
        if name.endswith("-dialog"):  # a modal covers the window, not the whole page
            target = page.locator("#entries .cell-button[title]").first
            for _ in range(6):  # a phone shows one day at a time (D-186): go to that day
                if target.is_visible():
                    break
                page.get_by_role("button", name="Previous day").click()
            target.click()
            page.locator("dialog[open]").wait_for()
            page.screenshot(path=path, animations=DONE)
            continue
        if name.endswith("-saved"):  # a change (an empty row changes no data): it saves itself
            page.get_by_role("button", name="+ Add row").click()
            adder = page.locator("dialog[open]")
            adder.get_by_label("Category").select_option(label="Holiday")
            adder.get_by_role("button", name="Add row", exact=True).click()
            page.locator('#entries tr[data-row-key="HOLIDAY:"]').wait_for()
            note = page.locator("#autosave-note[data-state=saved]")
            for _ in range(40):  # this browser's clock is ours: move it until the save is done
                if note.is_visible():
                    break
                page.clock.run_for(500)
                page.wait_for_timeout(100)
            note.wait_for()
        if name.endswith("-palette"):
            page.keyboard.press("Control+k")
            page.locator("#palette-input").fill("an")
            for _ in range(40):  # the search waits 150 ms on this browser's own clock
                if page.locator("#palette .palette-group").count() > 1:
                    break
                page.clock.run_for(200)
                page.wait_for_timeout(100)
            page.locator("#palette .palette-option").first.wait_for()
            page.wait_for_timeout(400)
            page.screenshot(path=path, animations=DONE)
            page.keyboard.press("Escape")
            continue
        if name.endswith("-shortcuts"):
            page.keyboard.press("?")
            page.locator("#shortcuts[open]").wait_for()
            page.wait_for_timeout(400)  # it has faded in
            page.screenshot(path=path, animations=DONE)
            page.keyboard.press("Escape")
            continue
        if name.endswith("-ending"):
            page.evaluate("document.getElementById('session-dialog').showModal()")
            page.wait_for_timeout(400)  # it has faded in
            page.screenshot(path=path, animations=DONE)
            page.evaluate("document.getElementById('session-dialog').close()")
            continue
        if name.endswith("-add-project"):  # a missing project, added from the grid (D-218)
            page.get_by_role("button", name="+ Add row").click()
            adder = page.locator("dialog[open]")
            adder.get_by_label("Category").select_option(label="Project work")
            adder.get_by_role("combobox", name="Project").fill("i-7781")
            choice = adder.get_by_role("option", name="Add project with code I-7781")
            for _ in range(40):  # the search waits 150 ms on this browser's own clock
                if choice.is_visible():
                    break
                page.clock.run_for(200)
                page.wait_for_timeout(100)
            choice.click()
            adder.get_by_label("Project name").fill("Warehouse check")
            adder.get_by_label("Description (optional)").fill("Yearly stock count in Dallas.")
            page.wait_for_timeout(400)
            page.screenshot(path=path, animations=DONE)
            page.keyboard.press("Escape")
            continue
        if name.endswith("-add-task"):  # a missing task, added from the grid (D-224)
            page.get_by_role("button", name="+ Add row").click()
            adder = page.locator("dialog[open]")
            adder.get_by_label("Category").select_option(label="Project work")
            adder.get_by_role("combobox", name="Project").fill("i-4711")
            option = adder.get_by_role("option", name="I-4711 Customer Portal")
            for _ in range(40):  # the search waits 150 ms on this browser's own clock
                if option.is_visible():
                    break
                page.clock.run_for(200)
                page.wait_for_timeout(100)
            option.click()
            adder.get_by_role("combobox", name="Task").fill("dm")
            choice = adder.get_by_role("option", name="Add task with code DM")
            for _ in range(40):
                if choice.is_visible():
                    break
                page.clock.run_for(200)
                page.wait_for_timeout(100)
            choice.click()
            adder.get_by_label("Task name").fill("Data migration")
            adder.get_by_label("Description (optional)").fill("Old records into the new CRM.")
            page.wait_for_timeout(400)
            page.screenshot(path=path, animations=DONE)
            page.keyboard.press("Escape")
            continue
        if name.endswith("-kept"):
            page.evaluate("document.querySelector('[data-role=kept-hours]').hidden = false")
        if name.endswith("-import-preview"):
            page.get_by_label("File:").set_input_files(TEMPLATE)
            page.get_by_role("button", name="Check file").click()
            page.locator("#import-preview").wait_for()
        if name.endswith("-menu"):
            page.locator("#sidebar-open").click()
            page.locator("#sidebar.show").wait_for()
            page.wait_for_timeout(400)  # the slide-in has finished
            page.screenshot(path=path, animations=DONE)
            continue
        height = page.evaluate("document.documentElement.scrollHeight")
        page.screenshot(
            path=path,
            animations=DONE,
            full_page=True,
            clip={"x": 0, "y": 0, "width": viewport["width"], "height": height},
        )
    for page in contexts.values():
        page.context.close()
