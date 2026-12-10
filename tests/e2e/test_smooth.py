"""Browser tests: Change 15, Part A — pages without a reload, autosave on the weekly grid,
the keyboard, and motion (D-179–D-182)."""

import re
from datetime import timedelta

from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import TimeEntry, Timesheet
from tests.e2e.conftest import E2E, PERIOD, THIS_WEEK, log_in, new_context
from tests.e2e.helpers import (
    MONDAY,
    PORTAL,
    add_row,
    cell,
    forget_toasts,
    open_cell,
    status_of,
    week_url,
)
from tests.factories import TEST_PASSWORD

pytestmark = E2E

TUESDAY = THIS_WEEK + timedelta(days=2)
LAST_WEEK = THIS_WEEK - timedelta(weeks=1)
# Something only a page that was never reloaded still has.
MARK = "window.__sameDocument = true"
MARKED = "window.__sameDocument === true"
CHARTS = "Object.keys(Chart.instances).length"


def menu(page, name):
    return page.locator("#main-menu").get_by_role("link", name=name, exact=True)


def crumbs(page):
    return page.locator(".app-crumbs li").all_text_contents()


def test_pages_change_without_a_reload(e2e_org, make_week, open_as):
    """T-318: E2E sidebar and in-page links swap only the main content: the document is never
    reloaded, the sidebar and top bar stay, and the active item, breadcrumbs, title and address
    follow; charts are drawn on each new page; Back and Forward work without a reload; reload
    and a typed address open the same page (D-179)."""
    make_week(e2e_org.dev1, LAST_WEEK)
    make_week(e2e_org.manager, LAST_WEEK)
    page = open_as(e2e_org.manager)
    page.goto(reverse("home"))
    page.evaluate(MARK)
    sidebar_box = page.locator("#sidebar").bounding_box()
    expect(page.locator("#hours-chart")).to_be_visible()
    assert page.evaluate(CHARTS) >= 1

    menu(page, "Timesheets").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")
    expect(page).to_have_url(re.compile(r"/timesheets/$"))
    expect(page).to_have_title(re.compile("timesheets", re.I))
    expect(menu(page, "Timesheets")).to_have_attribute("aria-current", "page")
    expect(menu(page, "Dashboard")).not_to_have_attribute("aria-current", "page")
    assert page.evaluate(MARKED)  # the same document: nothing was reloaded
    assert page.evaluate(CHARTS) == 0  # the Dashboard's charts went with it
    assert page.locator("#sidebar").bounding_box() == sidebar_box

    page.locator("#main").get_by_role("link", name=re.compile("Oct 11")).first.click()  # in-page
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 11, 2026")
    assert crumbs(page)[-1] == "Week of Oct 11" and page.evaluate(MARKED)
    panel = open_cell(page, PORTAL, LAST_WEEK + timedelta(days=1))  # the grid works after a swap
    expect(panel).to_contain_text("Feature work")  # a submitted week: read-only
    page.keyboard.press("Escape")

    menu(page, "Team").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Team")
    expect(page.locator("#team-hours-chart")).to_be_visible()
    assert page.evaluate(CHARTS) >= 1 and page.evaluate(MARKED)

    menu(page, "Project hours").click()
    expect(page).to_have_url(re.compile(r"/reports/project-hours/"))
    assert [text.strip() for text in crumbs(page)] == ["Reports", "Project hours"]
    expect(menu(page, "Project hours")).to_have_attribute("aria-current", "page")
    page.get_by_label("Period").select_option("custom")  # the filter form is wired up again
    expect(page.get_by_label("From")).to_be_visible()

    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_have_text("Team")
    expect(menu(page, "Team")).to_have_attribute("aria-current", "page")
    expect(page.locator("#team-hours-chart")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/team/$"))
    assert page.evaluate(MARKED) and page.evaluate(CHARTS) >= 1
    page.go_back()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 11, 2026")
    expect(menu(page, "Timesheets")).to_have_attribute("aria-current", "page")
    page.go_forward()
    expect(page.get_by_role("heading", level=1)).to_have_text("Team")
    assert page.evaluate(MARKED)

    page.locator("#who-am-i").click()  # the theme still works, and recolours the new charts
    page.get_by_role("button", name="Dark", exact=True).click()
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
    menu(page, "Dashboard").click()
    expect(page.locator("#hours-chart")).to_be_visible()
    assert page.evaluate("document.documentElement.dataset.bsTheme") == "dark"

    page.reload(wait_until="domcontentloaded")  # an ordinary load of the same address
    # A fresh page is simply there: the sidebar doesn't glide in (D-180).
    assert page.evaluate("document.getElementById('sidebar').getAnimations().length") == 0
    assert page.locator("#sidebar").bounding_box()["width"] == sidebar_box["width"]
    expect(page.locator("#hours-chart")).to_be_visible()
    assert not page.evaluate(MARKED)
    page.goto(reverse("team"))  # a deep link
    expect(page.get_by_role("heading", level=1)).to_have_text("Team")


def test_forms_messages_downloads_and_the_phone_menu_without_a_reload(e2e_org, make_week, open_as):
    """T-319: E2E a form sent from a swapped page saves and shows its message as a toast
    without a reload, and the next page doesn't keep it; a download still downloads; a page
    you may not open shows "Not allowed" inside the layout; on a phone the slide-in menu
    closes when a page is chosen; Log out and the Admin site load a whole page (D-179)."""
    make_week(e2e_org.dev1, LAST_WEEK)
    page = open_as(e2e_org.dev1)
    page.goto(reverse("home"))
    page.evaluate(MARK)
    menu(page, "Timesheets").click()
    page.locator("#main").get_by_role("link", name=re.compile("Oct 18")).first.click()
    add_row(page, "Project work", "I-001 Customer Portal")
    panel = open_cell(page, PORTAL, MONDAY)
    panel.get_by_label("Start").fill("09:00")
    panel.get_by_label("End").fill("12:00")
    panel.get_by_role("button", name="Done").click()
    forget_toasts(page)
    page.get_by_role("button", name="Save draft").click()
    expect(page.get_by_role("alert")).to_have_text("Draft saved.")
    expect(status_of(page)).to_have_text("Draft")
    assert page.evaluate(MARKED)
    assert TimeEntry.objects.filter(timesheet__week_start=THIS_WEEK).count() == 1

    menu(page, "Project hours").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Project hours")
    expect(page.get_by_role("alert")).to_have_count(0)  # the message stayed with its page
    with page.expect_download() as download:
        page.get_by_role("link", name="Download CSV").click()
    assert download.value.suggested_filename.endswith(".csv")
    expect(page.get_by_role("heading", level=1)).to_have_text("Project hours")
    assert page.evaluate(MARKED)

    page.evaluate(
        """() => {
          const link = document.createElement("a");
          link.href = "/team/";
          link.textContent = "To the team";
          document.getElementById("main").append(link);
          htmx.process(link);
        }"""
    )
    page.get_by_role("link", name="To the team").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Not allowed")
    expect(menu(page, "Dashboard")).to_be_visible()
    assert page.evaluate(MARKED)

    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#sidebar-open").click()
    menu(page, "Requests").click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("requests", ignore_case=True)
    expect(page.locator("#sidebar")).to_be_hidden()  # the menu slid away by itself
    assert page.evaluate(MARKED)

    page.set_viewport_size({"width": 1280, "height": 800})
    page.locator("#who-am-i").click()
    page.get_by_role("button", name="Log out").click()
    expect(page).to_have_url(re.compile(r"/login/"))
    assert not page.evaluate(MARKED)  # a whole page, as before

    admin = open_as(e2e_org.hr)
    admin.goto(reverse("home"))
    admin.evaluate(MARK)
    menu(admin, "Admin site").click()
    expect(admin).to_have_url(re.compile(r"/admin/$"))
    assert not admin.evaluate(MARKED)


def test_the_week_saves_itself(e2e_org, open_as):
    """T-320: E2E an open week saves itself shortly after a day is filled in: the note says
    "Saving…" then "Saved at …", the status becomes Draft and the hours are there after a
    reload; a week that breaks a rule, or a server that doesn't answer, shows "Could not save"
    and keeps the last good save; it is never submitted until Submit is pressed (D-181)."""
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    note = page.locator("#autosave-note")
    expect(note).to_be_hidden()
    expect(status_of(page)).to_have_text("Not started")
    add_row(page, "Project work", "I-001 Customer Portal")
    panel = open_cell(page, PORTAL, MONDAY)
    panel.get_by_label("Start").fill("09:00")
    panel.get_by_label("End").fill("12:00")
    page.wait_for_timeout(2000)  # still typing in the open day: nothing is saved yet
    assert TimeEntry.objects.count() == 0
    panel.get_by_role("button", name="Done").click()
    expect(note).to_have_text(re.compile(r"^Saved at \d{1,2}:\d{2} [AP]M$"))
    expect(status_of(page)).to_have_text("Draft")
    expect(page.locator("#tile-status")).to_contain_text("Draft")
    saved = TimeEntry.objects.get()
    assert (saved.work_date, saved.minutes) == (MONDAY, 180)
    assert Timesheet.objects.get().submitted_at is None

    page.reload()
    expect(cell(page, PORTAL, MONDAY)).to_contain_text("3.00")

    add_row(page, "Meetings")  # a meeting on top of the project work: an overlap
    panel = open_cell(page, "Meetings", MONDAY)
    panel.get_by_label("Start").fill("11:00")
    panel.get_by_label("End").fill("13:00")
    panel.get_by_role("button", name="Done").click()
    expect(note).to_contain_text("Could not save:")
    expect(note).to_contain_text("overlap")
    assert TimeEntry.objects.count() == 1  # the last good save is kept
    panel = open_cell(page, "Meetings", MONDAY)
    panel.get_by_label("Start").first.fill("12:00")
    panel.get_by_role("button", name="Done").click()
    expect(note).to_contain_text("Saved at")
    assert TimeEntry.objects.count() == 2

    page.route("**/autosave/", lambda route: route.abort())  # the server can't be reached
    panel = open_cell(page, PORTAL, TUESDAY)
    panel.get_by_label("Start").fill("09:00")
    panel.get_by_label("End").fill("10:00")
    panel.get_by_role("button", name="Done").click()
    expect(note).to_contain_text("Could not save — no answer from the server")
    assert TimeEntry.objects.count() == 2
    page.unroute("**/autosave/")
    forget_toasts(page)
    page.get_by_role("button", name="Save draft").click()  # the button always works
    expect(page.get_by_role("alert")).to_have_text("Draft saved.")
    assert TimeEntry.objects.count() == 3 and Timesheet.objects.get().status == "DRAFT"


def test_unsaved_changes_on_a_page_that_does_not_save_itself(e2e_org, browser, live_server):
    """T-321: E2E a manager's edit of an employee's week never saves itself; leaving it by a
    link inside the app with changes typed asks first — staying keeps the page and what was
    typed, leaving discards it — and nothing is saved either way (D-179, D-181)."""
    context = new_context(browser, live_server)
    page = context.new_page()
    answers = iter(["dismiss", "accept"])
    asked = []

    def answer(dialog):
        asked.append((dialog.type, dialog.message))
        getattr(dialog, next(answers))()

    page.on("dialog", answer)
    log_in(page, e2e_org.manager.email, TEST_PASSWORD)
    page.goto(reverse("approval_week_edit", args=[PERIOD, "DEV2", PERIOD]))
    expect(page.locator("#autosave-note")).to_have_count(0)
    add_row(page, "Project work", "I-001 Customer Portal")
    panel = open_cell(page, PORTAL, PERIOD + timedelta(days=1))
    panel.get_by_label("Start").fill("09:00")
    panel.get_by_label("End").fill("17:00")
    panel.get_by_role("button", name="Done").click()
    page.wait_for_timeout(2500)  # longer than the autosave delay: this page has none
    assert TimeEntry.objects.count() == 0

    menu(page, "Dashboard").click()  # "Leave without saving?" — no
    expect(cell(page, PORTAL, PERIOD + timedelta(days=1))).to_contain_text("8.00")
    assert asked == [
        ("confirm", "This week has changes that are not saved. Leave without saving them?")
    ]
    expect(page).to_have_url(re.compile(r"/edit/$"))
    menu(page, "Dashboard").click()  # — yes
    expect(page.get_by_role("heading", level=1)).to_contain_text("Dashboard")
    assert page.url.rstrip("/") == live_server.url
    assert len(asked) == 2 and TimeEntry.objects.count() == 0
    context.close()


def test_keyboard_and_reduced_motion(e2e_org, make_week, open_as):
    """T-322: E2E in the weekly grid the arrow keys move between day cells, Home / End jump to
    the first / last day, Enter opens the day and Esc closes it with the focus back on the
    cell; "?" opens the Keyboard shortcuts dialog (not while typing in a field) and so does
    the user menu; with "reduce motion" asked for, transitions and animations are off
    (D-180, D-182)."""
    make_week(e2e_org.dev1, THIS_WEEK, "DRAFT")
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    add_row(page, "PTO")
    expect(page.locator("#autosave-note")).to_contain_text("Saved at")
    monday = cell(page, PORTAL, MONDAY)
    monday.focus()
    page.keyboard.press("ArrowRight")
    expect(cell(page, PORTAL, TUESDAY)).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(cell(page, "PTO", TUESDAY)).to_be_focused()
    page.keyboard.press("ArrowDown")  # the last row: stays
    expect(cell(page, "PTO", TUESDAY)).to_be_focused()
    page.keyboard.press("End")
    expect(cell(page, "PTO", THIS_WEEK + timedelta(days=6))).to_be_focused()
    page.keyboard.press("Home")
    expect(cell(page, "PTO", THIS_WEEK)).to_be_focused()
    page.keyboard.press("ArrowLeft")  # the first day: stays
    expect(cell(page, "PTO", THIS_WEEK)).to_be_focused()
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowRight")
    expect(monday).to_be_focused()

    page.keyboard.press("Enter")
    panel = page.locator("dialog[open]")
    expect(panel.get_by_label("Reason").first).to_have_value("Feature work")
    assert panel.evaluate("e => getComputedStyle(e).transitionDuration").startswith("0.2s")
    panel.get_by_label("Reason").last.press("?")  # typing: a question mark is just a character
    expect(page.locator("#shortcuts")).to_be_hidden()
    panel.get_by_label("Reason").last.fill("")
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)
    expect(monday).to_be_focused()

    page.keyboard.press("?")
    shortcuts = page.locator("#shortcuts")
    expect(shortcuts).to_be_visible()
    expect(shortcuts).to_contain_text("Keyboard shortcuts")
    expect(shortcuts).to_contain_text("The same day, one row up / down")
    page.keyboard.press("Escape")
    expect(shortcuts).to_be_hidden()
    page.locator("#who-am-i").click()
    page.get_by_role("button", name=re.compile("Keyboard shortcuts")).click()
    expect(shortcuts).to_be_visible()
    shortcuts.get_by_role("button", name="Done").click()
    expect(shortcuts).to_be_hidden()

    page.emulate_media(reduced_motion="reduce")
    monday.click()
    expect(panel).to_be_visible()
    seconds = panel.evaluate("e => parseFloat(getComputedStyle(e).transitionDuration)")
    assert seconds < 0.001  # no movement for people who ask for none
    page.keyboard.press("Escape")
    assert (
        page.evaluate("getComputedStyle(document.getElementById('sidebar')).transitionDuration")
        != "0.2s"
    )
