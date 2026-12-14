"""Browser tests: Change 15, Part B — copy last week's rows, fill across, the command palette
and the phone's one-day view, each with Part A's safety nets (D-183–D-186)."""

import re
from datetime import timedelta

from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import TimeEntry
from tests.e2e.conftest import E2E, PERIOD, THIS_WEEK
from tests.e2e.helpers import (
    MONDAY,
    PORTAL,
    add_row,
    cell,
    forget_toasts,
    login_page_held,
    open_cell,
    status_of,
    week_url,
)
from tests.e2e.test_safety_nets import (
    EXPIRED,
    LEAVE,
    MARK,
    MARKED,
    answering,
    expire_login,
    fill,
    login_page_for,
    wait_for_question,
)

pytestmark = E2E

TUESDAY, WEDNESDAY, THURSDAY, FRIDAY = (THIS_WEEK + timedelta(days=n) for n in (2, 3, 4, 5))
LAST_WEEK = THIS_WEEK - timedelta(weeks=1)
PHONE = {"width": 390, "height": 844}


def this_week():
    return TimeEntry.objects.filter(timesheet__week_start=THIS_WEEK)


def grid_notice(page):
    return page.locator("[data-week-grid] [data-role=grid-notice]")


def wait_until(page, done):
    """Until the server has caught up (the grid saves itself a moment after a change)."""
    for _ in range(100):
        if done():
            return
        page.wait_for_timeout(100)
    raise AssertionError("it never happened")


def toast(page):
    return page.locator("#toasts .app-toast")


def test_copy_last_weeks_rows_in_the_browser(e2e_org, make_week, open_as):
    """T-334: E2E on an empty week "Copy last week's rows" adds last week's rows with every day
    empty and says so; nothing is saved until time is entered, and then the week saves itself
    as usual; the button is gone once the week has rows. With the login expired it leads to
    the login page and back to the week, never showing the login page in the grid (D-183)."""
    make_week(e2e_org.dev1, LAST_WEEK)
    make_week(e2e_org.dev2, LAST_WEEK)
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    copy = page.get_by_role("button", name="Copy last week's rows")
    expect(page.locator("#entries tr.grid-row")).to_have_count(0)
    copy.click()
    expect(page.locator("#entries tr.grid-row")).to_have_count(1)
    expect(grid_notice(page)).to_have_text(
        "Added 1 row from last week. Click a day to enter this week's time."
    )
    for day in range(7):  # rows only: no hours came along
        expect(cell(page, PORTAL, THIS_WEEK + timedelta(days=day))).to_have_text("")
    expect(page.locator("#entries [data-role=week-total]")).to_have_text("0.00")
    expect(copy).to_have_count(0)
    expect(cell(page, PORTAL, THIS_WEEK)).to_be_focused()
    page.wait_for_timeout(2500)  # longer than the autosave delay: empty rows save nothing
    assert this_week().count() == 0 and status_of(page).inner_text() == "Not started"

    fill(page, PORTAL, MONDAY, "09:00", "12:00")
    wait_until(page, lambda: this_week().count() == 1)  # the week saved itself
    assert this_week().get().minutes == 180

    other = open_as(e2e_org.dev2)  # the login runs out before the button is pressed
    other.goto(week_url(THIS_WEEK))
    expire_login()
    with login_page_held(other):
        other.get_by_role("button", name="Copy last week's rows").click()
        expect(toast(other)).to_have_text(EXPIRED)
        assert other.locator("#main input[type=password]").count() == 0
    expect(other).to_have_url(login_page_for(week_url(THIS_WEEK)))


def test_fill_across_in_the_browser(e2e_org, open_as):
    """T-335: E2E "Copy to other weekdays" in a day's box copies its time to Monday–Friday,
    skips the day where it would overlap and says which; the week then saves itself; an empty
    day says to enter time first. In a manager's edit the same button works and nothing is
    saved until the manager saves (D-184)."""
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    add_row(page, "Project work", "I-001 Customer Portal")
    add_row(page, "Meetings")
    fill(page, PORTAL, MONDAY, "09:00", "12:00")
    fill(page, "Meetings", WEDNESDAY, "10:00", "11:00")
    expect(page.locator("#autosave-note")).to_contain_text("Saved at")

    panel = open_cell(page, "Meetings", TUESDAY)  # nothing on this day yet
    panel.get_by_role("button", name="Copy to other weekdays").click()
    expect(panel.get_by_role("alert")).to_have_text(
        "Enter this day's time first, then copy it to the other weekdays."
    )
    page.keyboard.press("Escape")

    panel = open_cell(page, PORTAL, MONDAY)
    panel.get_by_role("button", name="Copy to other weekdays").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    expect(grid_notice(page)).to_have_text(
        "Copied to Tue, Thu and Fri. Skipped Wed (it would overlap other time that day). "
        "Save to keep this change."
    )
    for day, hours in ((TUESDAY, "3.00"), (WEDNESDAY, ""), (THURSDAY, "3.00"), (FRIDAY, "3.00")):
        expect(cell(page, PORTAL, day)).to_have_text(hours)
    expect(cell(page, PORTAL, THIS_WEEK)).to_have_text("")  # never the weekend
    expect(cell(page, PORTAL, MONDAY)).to_be_focused()
    expect(page.locator("#entries [data-role=week-total]")).to_have_text("13.00")
    wait_until(page, lambda: this_week().count() == 5)  # the week saved itself
    saved = sorted(this_week().values_list("work_date", "minutes"))
    assert saved == [(MONDAY, 180), (TUESDAY, 180), (WEDNESDAY, 60), (THURSDAY, 180), (FRIDAY, 180)]
    expect(status_of(page)).to_have_text("Draft")  # saved, never submitted

    manager = open_as(e2e_org.manager)
    manager.goto(reverse("approval_week_edit", args=[PERIOD, "DEV2", PERIOD]))
    monday = PERIOD + timedelta(days=1)
    add_row(manager, "Project work", "I-001 Customer Portal")
    fill(manager, PORTAL, monday, "09:00", "17:00")
    panel = open_cell(manager, PORTAL, monday)
    panel.get_by_role("button", name="Copy to other weekdays").click()
    expect(grid_notice(manager)).to_contain_text("Copied to Tue, Wed, Thu and Fri.")
    expect(manager.locator("#entries [data-role=week-total]")).to_have_text("40.00")
    manager.wait_for_timeout(2500)  # a manager's edit never saves itself
    assert TimeEntry.objects.filter(timesheet__employee=e2e_org.dev2).count() == 0
    forget_toasts(manager)
    manager.get_by_role("button", name="Save the week").click()
    expect(manager.get_by_role("alert")).to_contain_text("saved for Sara.")
    assert TimeEntry.objects.filter(timesheet__employee=e2e_org.dev2).count() == 5


def test_command_palette_in_the_browser(e2e_org, make_week, open_as, browser, live_server):
    """T-336: E2E Ctrl/⌘+K or the Search button opens the palette; typing finds pages, weeks,
    projects and — for a manager — their people; Up / Down and Enter open a result without a
    reload; Esc closes it; an employee finds no people. Opening a result from a manager's edit
    with unsaved changes asks first, and with the login expired the palette leads to the
    login page (D-185)."""
    make_week(e2e_org.dev1, LAST_WEEK)
    page = open_as(e2e_org.manager)
    page.goto(reverse("home"))
    page.evaluate(MARK)
    palette = page.locator("#palette")
    box = page.get_by_role("combobox", name=re.compile("^Search pages"))
    options = palette.get_by_role("option")
    page.keyboard.press("Control+k")
    expect(palette).to_be_visible()
    expect(box).to_be_focused()
    expect(options.first).to_have_text(re.compile("Dashboard"))  # nothing typed: the pages
    expect(palette.get_by_role("option", name=re.compile("Approvals"))).to_have_count(1)
    expect(palette.get_by_role("option", name=re.compile("Pay periods"))).to_have_count(0)

    box.fill("john")
    expect(options).to_have_count(1)
    expect(options.first).to_have_text(re.compile(r"John Kim\s*DEV1 · Team"))
    expect(options.first).to_have_class(re.compile("is-active"))
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", level=1)).to_contain_text("John Kim")
    expect(page).to_have_url(re.compile(r"/team/DEV1/$"))
    expect(palette).to_be_hidden()
    assert page.evaluate(MARKED)  # no reload

    page.get_by_role("button", name="Search").click()  # the button in the top bar
    box.fill("i-001")
    expect(options.first).to_have_text(re.compile("I-001"))  # this search's own result
    expect(options).to_have_count(1)
    options.first.click()
    project = e2e_org.project.pk  # links choose a project by its id (Change 20, D-220)
    expect(page).to_have_url(re.compile(rf"/reports/project-hours/\?project={project}$"))
    expect(page.get_by_role("heading", level=1)).to_have_text("Project hours")
    assert page.evaluate(MARKED)

    page.keyboard.press("Control+k")
    box.fill("pro")  # Up / Down move through the results, round and round
    expect(palette.get_by_role("option", name=re.compile("Dashboard"))).to_have_count(0)
    expect(options.first).to_have_text(re.compile("Approvals"))
    expect(options.first).to_have_class(re.compile("is-active"))
    page.keyboard.press("ArrowDown")
    expect(options.nth(1)).to_have_class(re.compile("is-active"))
    expect(box).to_have_attribute("aria-activedescendant", options.nth(1).get_attribute("id"))
    page.keyboard.press("ArrowUp")
    page.keyboard.press("ArrowUp")
    expect(options.last).to_have_class(re.compile("is-active"))
    page.keyboard.press("Escape")
    expect(palette).to_be_hidden()

    employee = open_as(e2e_org.dev1)  # an employee finds weeks, never people
    employee.goto(week_url(THIS_WEEK))
    add_row(employee, "PTO")
    panel = open_cell(employee, "PTO", MONDAY)
    employee.keyboard.press("Control+k")  # not on top of an open day
    expect(employee.locator("#palette")).to_be_hidden()
    panel.get_by_role("button", name="Done").click()
    employee.keyboard.press("Control+k")
    employee.locator("#palette-input").fill("sara")
    expect(employee.locator("#palette")).to_contain_text("Nothing found for “sara”.")
    employee.locator("#palette-input").fill("oct 11")
    employee.locator("#palette").get_by_role("option", name=re.compile("Week of Oct 11")).click()
    expect(employee.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 11")

    context, editor, asked = answering(browser, live_server, e2e_org.manager, "dismiss")
    editor.goto(reverse("approval_week_edit", args=[PERIOD, "DEV2", PERIOD]))
    add_row(editor, "Project work", "I-001 Customer Portal")
    monday = PERIOD + timedelta(days=1)
    fill(editor, PORTAL, monday, "09:00", "17:00")
    editor.keyboard.press("Control+k")
    editor.locator("#palette-input").fill("dashboard")
    found = editor.locator("#palette").get_by_role("option")
    expect(found.first).to_have_text(re.compile("Dashboard"))
    expect(found).to_have_count(1)
    editor.keyboard.press("Enter")
    wait_for_question(editor, asked, 1)  # "Leave without saving?" — no
    assert asked == [LEAVE]
    expect(editor).to_have_url(re.compile(r"/edit/$"))
    expect(cell(editor, PORTAL, monday)).to_contain_text("8.00")
    context.close()

    expire_login()
    with login_page_held(page):
        page.keyboard.press("Control+k")
        expect(toast(page)).to_have_text(EXPIRED)
    expect(page).to_have_url(login_page_for(f"/reports/project-hours/?project={project}"))


def test_reopened_palette_starts_empty(e2e_org, open_as):
    """T-352: E2E a palette that is opened again never shows the last search's results while
    the new answer is on its way — Enter pressed at once opens nothing — and shows the pages
    as soon as the answer is in (D-185)."""
    page = open_as(e2e_org.manager)
    page.goto(reverse("home"))
    palette = page.locator("#palette")
    options = palette.get_by_role("option")
    page.keyboard.press("Control+k")
    page.locator("#palette-input").fill("john")
    expect(options.first).to_have_text(re.compile("John Kim"))
    page.keyboard.press("Escape")
    expect(palette).to_be_hidden()

    held = []
    page.route("**/search/**", lambda route: held.append(route))  # the answer is kept back
    page.keyboard.press("Control+k")
    expect(palette).to_be_visible()
    expect(options).to_have_count(0)  # not John Kim
    page.keyboard.press("Enter")  # nothing to open
    expect(palette).to_be_visible()
    expect(page).to_have_url(re.compile(r"/$"))
    for route in held:
        route.continue_()
    page.unroute("**/search/**")
    expect(options.first).to_have_text(re.compile("Dashboard"))


def test_phone_day_view(e2e_org, make_week, open_as):
    """T-337: E2E at phone width the weekly grid shows one day at a time — today in the current
    week — with previous / next day and the week total always in view; the page and the grid
    don't scroll sideways; a day filled in there saves like any other and the total follows;
    Left / Right change the day; a read-only week starts on Monday; on a wide screen every
    day is shown again and the day bar is gone (D-186)."""
    make_week(e2e_org.dev1, THIS_WEEK, "DRAFT")
    make_week(e2e_org.dev1, LAST_WEEK)
    page = open_as(e2e_org.dev1)
    page.set_viewport_size(PHONE)
    page.goto(week_url(THIS_WEEK))
    bar = page.locator("[data-role=day-nav]")
    day_name = bar.locator("[data-role=day-name]")
    expect(bar).to_be_visible()
    expect(day_name).to_have_text("Wed, Oct 21, 2026 · Today")
    expect(bar.locator("[data-role=day-nav-total]")).to_have_text("40.00")
    expect(cell(page, PORTAL, WEDNESDAY)).to_be_visible()
    for day in (MONDAY, TUESDAY, THURSDAY):
        expect(cell(page, PORTAL, day)).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth") <= PHONE["width"]
    scroller = page.locator(".grid-scroll")
    assert scroller.evaluate("e => e.scrollWidth <= e.clientWidth")  # nothing to scroll sideways

    bar.get_by_role("button", name="Next day").click()
    expect(day_name).to_have_text("Thu, Oct 22, 2026")
    expect(cell(page, PORTAL, THURSDAY)).to_be_visible()
    for _ in range(2):
        bar.get_by_role("button", name="Previous day").click()
    expect(day_name).to_have_text("Tue, Oct 20, 2026")
    panel = open_cell(page, PORTAL, TUESDAY)
    panel.get_by_label("End").first.fill("18:00")
    panel.get_by_role("button", name="Done").click()
    expect(cell(page, PORTAL, TUESDAY)).to_have_text("9.00")
    expect(bar.locator("[data-role=day-nav-total]")).to_have_text("41.00")  # the week, live
    wait_until(page, lambda: this_week().filter(work_date=TUESDAY, minutes=540).exists())
    assert this_week().count() == 5  # the hidden days were saved with it, untouched

    cell(page, PORTAL, TUESDAY).focus()
    page.keyboard.press("ArrowRight")  # the keyboard changes the day too
    expect(day_name).to_have_text("Wed, Oct 21, 2026 · Today")
    expect(cell(page, PORTAL, WEDNESDAY)).to_be_focused()
    for _ in range(3):
        bar.get_by_role("button", name="Previous day").click()
    expect(day_name).to_have_text("Sun, Oct 18, 2026")
    expect(bar.get_by_role("button", name="Previous day")).to_be_disabled()

    page.goto(week_url(LAST_WEEK))  # a submitted week: read-only, starts on its Monday
    expect(day_name).to_have_text("Mon, Oct 12, 2026")
    expect(bar.locator("[data-role=day-nav-total]")).to_have_text("40.00")
    panel = open_cell(page, PORTAL, LAST_WEEK + timedelta(days=1))
    expect(panel).to_contain_text("Feature work")
    page.keyboard.press("Escape")

    page.set_viewport_size({"width": 1280, "height": 800})
    expect(bar).to_be_hidden()
    for day in range(7):
        expect(cell(page, PORTAL, LAST_WEEK + timedelta(days=day))).to_be_visible()
