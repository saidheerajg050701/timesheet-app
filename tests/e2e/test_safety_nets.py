"""Browser tests: what happens when things go wrong without page reloads (Change 15, D-179,
D-181) — the login has expired, the server answers with an error, and unsaved changes when
leaving by a link or by Back."""

import re
from datetime import timedelta
from urllib.parse import quote

from django.contrib.sessions.models import Session
from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import TimeEntry
from tests.e2e.conftest import E2E, PERIOD, THIS_WEEK, log_in, log_in_here, new_context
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
from tests.factories import TEST_PASSWORD

pytestmark = E2E

TUESDAY = THIS_WEEK + timedelta(days=2)
MARK = "window.__sameDocument = true"
MARKED = "window.__sameDocument === true"
LEAVE = ("confirm", "This week has changes that are not saved. Leave without saving them?")
EXPIRED = "Your login has expired. Taking you to the login page…"


def menu(page, name):
    return page.locator("#main-menu").get_by_role("link", name=name, exact=True)


def expire_login():
    """The session ends on the server, as when it runs out; the browser doesn't know yet."""
    Session.objects.all().delete()


def login_page_for(path):
    """The login page that returns to `path` afterwards."""
    return re.compile(re.escape(f"/login/?next={quote(path, safe='/')}") + "$")


def fill(page, row, day, start, end):
    panel = open_cell(page, row, day)
    panel.get_by_label("Start").fill(start)
    panel.get_by_label("End").fill(end)
    panel.get_by_role("button", name="Done").click()


def answering(browser, live_server, employee, *answers):
    """A logged-in page whose "Leave without saving?" questions are answered in turn
    ("dismiss" = stay, "accept" = leave); returns (context, page, the questions asked)."""
    context = new_context(browser, live_server)
    page = context.new_page()
    queue, asked = list(answers), []

    def answer(dialog):
        asked.append((dialog.type, dialog.message))
        getattr(dialog, queue.pop(0))()

    page.on("dialog", answer)
    log_in(page, employee.email, TEST_PASSWORD)
    return context, page, asked


def wait_for_question(page, asked, count):
    """Until the page has asked `count` questions (a week that saves itself tries first)."""
    for _ in range(100):
        if len(asked) >= count:
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"asked {len(asked)} question(s), expected {count}")


def test_expired_login_on_a_link_a_button_and_back(e2e_org, open_as):
    """T-323: E2E with the login expired, a sidebar link, a form button and the browser's Back
    each land on the real login page (a whole page, no sidebar, nothing half-drawn), and
    logging in returns to the page that was asked for (D-179)."""
    page = open_as(e2e_org.dev1)
    page.goto(reverse("home"))
    menu(page, "Timesheets").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")
    page.evaluate(MARK)

    expire_login()
    menu(page, "Requests").click()  # a link
    expect(page).to_have_url(login_page_for(reverse("requests")))
    expect(page.get_by_role("button", name="Log in")).to_be_visible()
    expect(page.locator("#sidebar")).to_have_count(0)
    assert not page.evaluate(MARKED)  # a whole new page
    log_in_here(page, e2e_org.dev1.email)
    expect(page.get_by_role("heading", level=1)).to_have_text("My change requests")

    page.goto(week_url(THIS_WEEK))
    expire_login()
    page.get_by_role("button", name="Save draft").click()  # a button
    expect(page).to_have_url(login_page_for(week_url(THIS_WEEK)))
    expect(page.locator("#sidebar")).to_have_count(0)
    log_in_here(page, e2e_org.dev1.email)
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 18, 2026")

    menu(page, "Timesheets").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")
    menu(page, "Requests").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("My change requests")
    expire_login()
    page.go_back()  # Back
    expect(page).to_have_url(login_page_for(reverse("timesheets")))
    expect(page.get_by_role("button", name="Log in")).to_be_visible()
    expect(page.locator("#sidebar")).to_have_count(0)


def test_expired_login_while_working_on_a_week(e2e_org, open_as):
    """T-324: E2E with the login expired, the grid saving itself, a row action and the live day
    summary never put the login page inside the week: the person is told the login has
    expired (the autosave note gives that reason), is taken to the login page, and after
    logging in is back on the same week with what had been saved (D-179, D-181)."""
    page = open_as(e2e_org.dev1)
    week = week_url(THIS_WEEK)
    page.goto(week)
    add_row(page, "Project work", "I-001 Customer Portal")
    fill(page, PORTAL, MONDAY, "09:00", "12:00")
    note = page.locator("#autosave-note")
    expect(note).to_contain_text("Saved at")
    expect(status_of(page)).to_have_text("Draft")  # Monday is in it, not only the empty new row
    login_fields = page.locator("#main input[type=password]")

    # Autosave (the day summary is held back here, so the autosave is what finds out).
    page.route("**/totals/", lambda route: route.abort())
    expire_login()
    with login_page_held(page):
        fill(page, PORTAL, TUESDAY, "09:00", "10:00")
        expect(note).to_contain_text("Could not save: your login has ended.")
        expect(page.locator("#toasts .app-toast")).to_have_text(EXPIRED)
        assert login_fields.count() == 0 and page.locator("#entries").count() == 1
    expect(page).to_have_url(login_page_for(week))
    page.unroute("**/totals/")
    log_in_here(page, e2e_org.dev1.email)
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 18, 2026")
    expect(cell(page, PORTAL, MONDAY)).to_contain_text("3.00")  # what had been saved
    assert TimeEntry.objects.count() == 1  # Tuesday never reached the server

    # A row action.
    expire_login()
    with login_page_held(page):
        page.get_by_role("button", name=f"Row actions for {PORTAL}").click()
        page.get_by_role("button", name="Delete row").click()
        page.locator("dialog[open]").get_by_role("button", name="Delete row").click()
        expect(page.locator("#toasts .app-toast")).to_have_text(EXPIRED)
        assert login_fields.count() == 0 and page.locator("#entries").count() == 1
    expect(page).to_have_url(login_page_for(week))
    log_in_here(page, e2e_org.dev1.email)
    expect(cell(page, PORTAL, MONDAY)).to_contain_text("3.00")  # the row was not deleted

    # The live day summary, while typing in an open day.
    expire_login()
    with login_page_held(page):
        panel = open_cell(page, PORTAL, TUESDAY)
        panel.get_by_label("Start").fill("09:00")
        panel.get_by_label("End").fill("10:00")
        expect(page.locator("#toasts .app-toast")).to_have_text(EXPIRED)
        assert login_fields.count() == 0 and page.locator("#day-summary").count() == 1
    expect(page).to_have_url(login_page_for(week))
    assert TimeEntry.objects.count() == 1


def test_not_found_and_server_errors_without_a_reload(e2e_org, open_as):
    """T-325: E2E a link to a page that doesn't exist shows "Page not found" inside the layout
    without a reload; a link whose page fails on the server opens the real error page; a
    button whose save fails on the server leaves the page as it is and says so (D-179)."""
    page = open_as(e2e_org.dev1)
    page.goto(reverse("home"))
    page.evaluate(MARK)
    page.evaluate(
        """() => {
          const link = document.createElement("a");
          link.href = "/no-such-page/";
          link.textContent = "A broken link";
          document.getElementById("main").append(link);
          htmx.process(link);
        }"""
    )
    page.get_by_role("link", name="A broken link").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Page not found")
    expect(menu(page, "Dashboard")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/no-such-page/$"))
    assert page.evaluate(MARKED)

    def fail(route):
        route.fulfill(status=500, content_type="text/html", body="<h1>Something went wrong</h1>")

    page.route("**/requests/", fail)  # the server fails on a page
    menu(page, "Requests").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("Something went wrong")
    expect(page).to_have_url(re.compile(r"/requests/$"))
    assert not page.evaluate(MARKED)  # the real error page, loaded the ordinary way
    page.unroute("**/requests/")

    page.goto(week_url(THIS_WEEK))
    page.evaluate(MARK)
    add_row(page, "Project work", "I-001 Customer Portal")

    def fail_saving(route):
        if route.request.method == "POST":
            fail(route)
        else:
            route.continue_()

    page.route(f"**{week_url(THIS_WEEK)}", fail_saving)  # the server fails on Save draft
    forget_toasts(page)
    page.get_by_role("button", name="Save draft").click()
    expect(page.get_by_role("alert")).to_have_text(
        "Something went wrong on the server. Reload the page to see what was saved."
    )
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 18, 2026")
    expect(cell(page, PORTAL, MONDAY)).to_be_visible()  # the page is as it was
    assert page.evaluate(MARKED)


def test_leaving_my_own_week_after_a_failed_autosave(e2e_org, browser, live_server):
    """T-326: E2E on my own week, when the autosave has failed, leaving by a link or by the
    browser's Back first tries to save again and then asks "Leave without saving?": staying
    keeps the page, its address and what was typed; leaving discards it. When the autosave
    works, Back saves and asks nothing (D-179, D-181)."""
    context, page, asked = answering(
        browser, live_server, e2e_org.dev1, "dismiss", "dismiss", "accept"
    )
    page.goto(reverse("home"))
    menu(page, "Timesheets").click()
    page.locator("#main").get_by_role("link", name=re.compile("Oct 18")).first.click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 18, 2026")
    page.evaluate(MARK)
    page.route("**/autosave/", lambda route: route.abort())  # the server can't be reached
    add_row(page, "Project work", "I-001 Customer Portal")
    fill(page, PORTAL, MONDAY, "09:00", "12:00")
    expect(page.locator("#autosave-note")).to_contain_text("Could not save")

    menu(page, "Dashboard").click()  # a link — stay
    wait_for_question(page, asked, 1)
    expect(cell(page, PORTAL, MONDAY)).to_contain_text("3.00")
    expect(page).to_have_url(re.compile(re.escape(week_url(THIS_WEEK)) + "$"))

    page.go_back()  # Back — stay
    wait_for_question(page, asked, 2)
    expect(page).to_have_url(re.compile(re.escape(week_url(THIS_WEEK)) + "$"))
    expect(page.get_by_role("heading", level=1)).to_contain_text("Week of Sunday, Oct 18, 2026")
    expect(cell(page, PORTAL, MONDAY)).to_contain_text("3.00")
    assert asked == [LEAVE, LEAVE] and page.evaluate(MARKED)

    page.go_back()  # Back — leave
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")
    expect(page).to_have_url(re.compile(r"/timesheets/$"))
    assert asked == [LEAVE, LEAVE, LEAVE] and TimeEntry.objects.count() == 0
    assert page.evaluate(MARKED)

    page.unroute("**/autosave/")  # the server is back: Back saves and asks nothing
    page.locator("#main").get_by_role("link", name=re.compile("Oct 18")).first.click()
    add_row(page, "Project work", "I-001 Customer Portal")
    fill(page, PORTAL, MONDAY, "09:00", "12:00")
    page.go_back()  # sooner than the autosave delay
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")
    assert len(asked) == 3 and TimeEntry.objects.get().minutes == 180
    context.close()


def test_back_on_a_managers_edit_asks_first(e2e_org, browser, live_server):
    """T-327: E2E on a manager's edit of an employee's week (which never saves itself), the
    browser's Back with changes typed asks first: staying keeps the page, its address and
    what was typed; leaving goes back; nothing is saved either way (D-179)."""
    context, page, asked = answering(browser, live_server, e2e_org.manager, "dismiss", "accept")
    page.goto(reverse("approval_detail", args=[PERIOD, "DEV2"]))
    page.get_by_role("link", name="Edit week 1").click()
    expect(page).to_have_url(re.compile(r"/edit/$"))
    page.evaluate(MARK)
    add_row(page, "Project work", "I-001 Customer Portal")
    monday = PERIOD + timedelta(days=1)
    fill(page, PORTAL, monday, "09:00", "17:00")

    page.go_back()  # stay
    expect(page).to_have_url(re.compile(r"/edit/$"))
    expect(cell(page, PORTAL, monday)).to_contain_text("8.00")
    assert asked == [LEAVE] and page.evaluate(MARKED)

    page.go_back()  # leave
    expect(page.locator("#week-1")).to_contain_text("Not submitted by employee")
    expect(page).to_have_url(re.compile(rf"/approvals/{PERIOD.isoformat()}/DEV2/$"))
    assert asked == [LEAVE, LEAVE] and TimeEntry.objects.count() == 0
    assert page.evaluate(MARKED)
    context.close()


def test_back_never_shows_a_saved_copy_after_the_login_ended(e2e_org, open_as):
    """T-358: E2E a page opened as a whole page (typed address, reload) is not kept by the
    browser: when the login has ended on the server, Back asks the server and lands on the
    login page instead of showing the saved copy — Project budget with its rates (D-192)."""
    page = open_as(e2e_org.manager)
    page.goto(reverse("project_budget"))
    expect(page.get_by_role("heading", level=1)).to_have_text("Project budget")
    page.goto(reverse("timesheets"))
    expect(page.get_by_role("heading", level=1)).to_have_text("My timesheets")

    expire_login()
    page.go_back()
    expect(page).to_have_url(login_page_for(reverse("project_budget")))
    expect(page.get_by_role("button", name="Log in")).to_be_visible()
    expect(page.locator("#sidebar")).to_have_count(0)
    page.go_forward()
    expect(page).to_have_url(login_page_for(reverse("timesheets")))
