"""Browser tests: the layout of Change 14 — theme, sidebar, Approvals filter tabs, the one
page width and the report filter bar (D-176, D-177, D-178)."""

from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import PeriodApproval
from tests.e2e.conftest import E2E, PERIOD
from tests.e2e.helpers import WEEK2, forget_toasts

pytestmark = E2E
THEME = "document.documentElement.getAttribute('data-bs-theme')"


def choose_theme(page, name):
    page.locator("#who-am-i").click()
    page.get_by_role("button", name=name, exact=True).click()


def test_theme_follows_the_system_and_the_choice_is_remembered(e2e_org, open_as):
    """T-305: E2E the theme follows the system setting; choosing Dark or Light in the user
    menu wins, is remembered after a reload and on other pages, and System goes back to
    following the system; the page's colours really change (D-176)."""
    page = open_as(e2e_org.dev1)
    page.emulate_media(color_scheme="light")
    page.goto(reverse("home"))
    assert page.evaluate(THEME) == "light"
    light_background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    page.emulate_media(color_scheme="dark")  # the system switches: the page follows at once
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
    dark_background = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert dark_background != light_background

    choose_theme(page, "Light")
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "light")
    page.reload()
    assert page.evaluate(THEME) == "light"  # remembered, although the system says dark
    page.goto(reverse("timesheets"))
    assert page.evaluate(THEME) == "light"
    page.locator("#who-am-i").click()
    expect(page.get_by_role("button", name="Light", exact=True)).to_have_attribute(
        "aria-pressed", "true"
    )
    page.get_by_role("button", name="System", exact=True).click()
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
    page.reload()
    assert page.evaluate(THEME) == "dark"
    assert page.evaluate("localStorage.getItem('ts-theme')") is None


def test_sidebar_collapses_and_slides_in_on_a_phone(e2e_org, open_as):
    """T-306: E2E on a desktop the sidebar collapses to icons with one button and stays
    collapsed after a reload, its links still named for keyboard and screen-reader users; at
    phone width it is hidden until the menu button slides it in, and Escape closes it (D-176)."""
    page = open_as(e2e_org.manager)
    page.set_viewport_size({"width": 1280, "height": 800})
    sidebar = page.locator("#sidebar")
    approvals = sidebar.get_by_role("link", name="Approvals")
    expect(approvals).to_be_visible()
    assert sidebar.bounding_box()["width"] == 248
    toggle = page.locator("#sidebar-collapse")
    toggle.click()
    expect(page.locator("html")).to_have_class("sidebar-collapsed")
    expect(toggle).to_have_attribute("aria-pressed", "true")
    expect(sidebar).to_have_css("width", "68px")  # once the width has glided there (D-180)
    page.reload()
    expect(page.locator("html")).to_have_class("sidebar-collapsed")
    page.keyboard.press("Tab")  # the skip link first, for keyboard users
    expect(page.get_by_role("link", name="Skip to the content")).to_be_focused()
    approvals.click()  # still a named link
    expect(page.get_by_role("heading", name="Approvals", level=1)).to_be_visible()
    expect(sidebar.get_by_role("link", name="Approvals")).to_have_attribute("aria-current", "page")
    page.locator("#sidebar-collapse").click()
    expect(page.locator("html")).not_to_have_class("sidebar-collapsed")

    page.set_viewport_size({"width": 390, "height": 844})
    expect(sidebar).to_be_hidden()
    expect(page.locator("#sidebar-collapse")).to_be_hidden()
    page.locator("#sidebar-open").click()
    expect(sidebar.get_by_role("link", name="Change requests")).to_be_visible()
    expect(sidebar).to_be_focused()  # slid in: the keyboard is inside the menu now
    page.keyboard.press("Escape")
    expect(sidebar).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_approval_filter_tabs_only_filter_the_screen(e2e_org, make_week, open_as):
    """T-307: E2E the Approvals filter tabs hide and show rows at once without reloading; a
    ticked row that gets hidden is unticked, so Bulk approve only acts on rows on screen; who
    can be approved is unchanged (D-177)."""
    make_week(e2e_org.dev1, PERIOD)
    make_week(e2e_org.dev1, WEEK2)  # John: clean, can be bulk approved; Sara: locked
    page = open_as(e2e_org.manager)
    page.goto(f"{reverse('approvals')}?period={PERIOD.isoformat()}")
    john = page.locator('tr[data-employee="DEV1"]')
    sara = page.locator('tr[data-employee="DEV2"]')
    tabs = page.locator("#approval-filters")
    expect(page.locator("#tile-ready")).to_contain_text("1")
    expect(page.locator("#tile-locked")).to_contain_text("2")  # Sara and Ravi never submitted

    john.get_by_role("checkbox").check()
    tabs.get_by_role("button", name="Locked").click()
    expect(john).to_be_hidden()
    expect(sara).to_be_visible()
    expect(tabs.get_by_role("button", name="Locked")).to_have_attribute("aria-pressed", "true")
    assert page.url.endswith(f"?period={PERIOD.isoformat()}")  # nothing was reloaded
    forget_toasts(page)
    page.get_by_role("button", name="Bulk approve selected").click()
    expect(page.get_by_role("alert")).to_have_text("Nothing was selected.")
    assert not PeriodApproval.objects.filter(status="APPROVED").exists()

    tabs = page.locator("#approval-filters")
    tabs.get_by_role("button", name="Overtime").click()
    expect(page.locator("#filter-empty")).to_be_visible()
    tabs.get_by_role("button", name="Ready").click()
    expect(page.locator('tr[data-employee="DEV1"]')).to_be_visible()
    expect(page.locator('tr[data-employee="DEV2"]')).to_be_hidden()
    page.locator('tr[data-employee="DEV1"]').get_by_role("checkbox").check()
    forget_toasts(page)
    page.get_by_role("button", name="Bulk approve selected").click()
    expect(page.get_by_role("alert")).to_have_text("Approved 1: John Kim.")
    approved = PeriodApproval.objects.get(status="APPROVED")
    assert approved.employee == e2e_org.dev1


def test_pages_share_one_left_edge_and_the_filter_bar_is_one_row(e2e_org, open_as):
    """T-311: E2E the content starts at the same left edge and has the same width on the
    Dashboard, My timesheets, Team, Approvals, Project hours, Project budget and Pay periods,
    right beside the sidebar; on a laptop the report filters and the Apply button are on one
    row, with the top bar saying "Reports › Project hours" (D-178)."""
    page = open_as(e2e_org.hr)
    page.set_viewport_size({"width": 1440, "height": 900})
    boxes = {}
    names = ("home", "timesheets", "team", "approvals", "project_hours", "project_budget")
    for name in (*names, "payroll"):
        page.goto(reverse(name))
        box = page.locator("main#main").bounding_box()
        heading = page.locator("main#main h1").bounding_box()
        boxes[name] = (box["x"], box["width"], heading["x"])
    assert len(set(boxes.values())) == 1, boxes
    column = page.locator(".app-sidebar-column").bounding_box()
    assert boxes["home"][0] == column["x"] + column["width"]  # right beside the sidebar

    page.goto(reverse("project_hours"))
    expect(page.locator("nav.app-crumbs li")).to_have_text(["Reports", "Project hours"])
    bar = page.locator("#report-filters")
    tops = {
        round(bar.locator(selector).bounding_box()["y"])
        for selector in ("#id_period", "#id_hours", "#id_scope", "#report-project")
    }
    assert len(tops) == 1, tops  # every control on the same line
    apply = bar.get_by_role("button", name="Apply").bounding_box()
    search = bar.locator("#report-project").bounding_box()
    assert abs(apply["y"] - search["y"]) < 4 and apply["x"] > search["x"]
