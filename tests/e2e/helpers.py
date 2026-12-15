"""Shared helpers of the browser tests (D-94): addresses, grid cells and dialogs, the project
search box, row menus and report downloads."""

import re
from contextlib import contextmanager
from datetime import timedelta

from django.urls import reverse
from playwright.sync_api import expect

from tests.e2e.conftest import PERIOD, THIS_WEEK

NEW_PASSWORD = "Brand-New-Pass-2026"
WEEK2 = PERIOD + timedelta(weeks=1)

MONDAY = THIS_WEEK + timedelta(days=1)  # weeks start on Sunday (D-111)


def week_url(week):
    return reverse("timesheet_week", args=[week])


def forget_toasts(page):
    """Take the messages already on the page away, just before an action whose own message the
    test waits for. A "Draft saved." stays for 6 seconds: without this, a second Save draft is
    "confirmed" at once by the first one's message, and the test reads the database while the
    save is still running (T-342). The next `expect(page.get_by_role("alert"))` can then only
    be answered by the action's own message, which arrives with the page that follows it."""
    page.evaluate("document.querySelectorAll('#toasts .app-toast').forEach(t => t.remove())")


# The app shows "Your login has expired" for 1.2 seconds, then leaves (TS.toLogin in js/app.js).
HOLD_LEAVING = """() => {
  const start = window.setTimeout;
  const held = [];
  window.setTimeout = (run, wait, ...rest) =>
    wait === 1200 ? held.push(run) : start(run, wait, ...rest);
  window.leaveNow = () => {
    window.setTimeout = start;
    held.forEach((run) => start(run, 0));
    return held.length;
  };
}"""


@contextmanager
def login_page_held(page):
    """Inside this block the page that says "Your login has expired" stays until it has been
    checked, however slow the machine is; after the block it leaves for the login page."""
    page.evaluate(HOLD_LEAVING)
    yield
    assert page.evaluate("window.leaveNow()") == 1  # it was about to leave, once


def status_of(page):
    return page.locator("#week-status")


PORTAL = "I-001 Customer Portal · DEV Development"

BREAK = "Break (unpaid)"


def cell(page, row, day):
    """A grid cell's button, e.g. cell(page, PORTAL, date(2026, 10, 19)) (D-106)."""
    name = re.escape(f"{row}, {day:%a %b %-d}:").replace("/", r"\/")  # Playwright: /…/ regex
    return page.get_by_role("button", name=re.compile(f"^{name}"))


def show_day(page, day):
    """On a phone the grid shows one day at a time (D-186): step to `day` with the day bar,
    as a person would. Does nothing on a wide screen."""
    bar = page.locator("[data-role=day-nav]").first
    if not bar.is_visible():
        return
    wanted = (day.weekday() + 1) % 7  # columns run Sunday (0) to Saturday (6)
    table = page.locator("table.week-grid").first
    for _ in range(7):
        shown = int(table.get_attribute("data-day-shown"))
        if shown == wanted:
            return
        bar.get_by_role("button", name="Next day" if shown < wanted else "Previous day").click()


def open_cell(page, row, day):
    show_day(page, day)
    cell(page, row, day).click()
    panel = page.locator("dialog[open]")
    expect(panel).to_be_visible()
    return panel


def pick_project(panel, project, typed=None):
    """Search the dialog's project box (its I-code unless told otherwise) and click the
    project, e.g. pick_project(panel, "I-002 Mobile App") (D-157)."""
    panel.get_by_label("Project", exact=True).fill(typed or project.split()[0])
    panel.get_by_role("option", name=project).click()


def pick_task(panel, task, typed=None):
    """Search the dialog's task box (the task's code unless told otherwise) and click the task,
    e.g. pick_task(panel, "TST Testing & QA") (D-152, D-224)."""
    panel.get_by_role("combobox", name="Task").fill(typed or task.split()[0])
    panel.get_by_role("listbox", name="Tasks").get_by_role("option", name=task).click()


def add_row(page, category, project=None, task="DEV Development"):
    """+ Add row; project work also chooses the project, then one of its tasks (D-152)."""
    page.get_by_role("button", name="+ Add row").click()
    panel = page.locator("dialog[open]")
    panel.get_by_label("Category").select_option(label=category)
    if project:
        pick_project(panel, project)
        pick_task(panel, task)
    panel.get_by_role("button", name="Add row", exact=True).click()


# Is the element fully inside the window and the top element at its left, middle and right
# (not covered by another row, not clipped by the scrolling table or the card)?

ON_TOP = """(el) => {
  const r = el.getBoundingClientRect();
  const inside = r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight;
  const y = r.top + r.height / 2;
  return inside && [r.left + 4, r.left + r.width / 2, r.right - 4].every((x) => {
    const hit = document.elementFromPoint(x, y);
    return hit === el || el.contains(hit);
  });
}"""

MENU_ITEMS = ("Change row", "Delete row")


def row_menu(page, name):
    """Open a row's ⋮ menu with a real click (D-129): both items visible, on top of everything,
    and the menu starts at the ⋮ button. Returns (toggle, menu)."""
    toggle = page.get_by_role("button", name=f"Row actions for {name}")
    label = page.locator("#entries tr.grid-row", has=toggle).locator(".grid-label-text")
    button, text = toggle.bounding_box(), label.bounding_box()
    assert button["x"] >= text["x"] + text["width"] - 1, name  # right of the name …
    assert button["y"] < text["y"] + text["height"], name  # … on its first line, not below
    toggle.click()
    menu = page.locator(".row-actions .dropdown-menu.show")
    expect(menu).to_have_count(1)
    for item in MENU_ITEMS:
        button = menu.get_by_role("button", name=item)
        expect(button).to_be_visible()
        assert button.evaluate(ON_TOP), f"{name}: {item!r} is covered, clipped or off screen"
    assert abs(menu.bounding_box()["x"] - toggle.bounding_box()["x"]) <= 2, name  # aligned
    return toggle, menu


def menu_item(page, name, item):
    """Open the row's menu and click one of its items, both for real; returns the dialog."""
    _, menu = row_menu(page, name)
    menu.get_by_role("button", name=item).click()
    return page.locator("dialog[open]")


REPORT_FILES = "2026-09-27_to_2026-10-10"  # the last pay period at the e2e clock


def downloads(page, prefix):
    """Download the report's Excel and CSV; returns their file names."""
    names = []
    for link in ("Download Excel", "Download CSV"):
        with page.expect_download() as download:
            page.get_by_role("link", name=link).click()
        names.append(download.value.suggested_filename)
    assert names == [f"{prefix}{REPORT_FILES}.xlsx", f"{prefix}{REPORT_FILES}.csv"]
    return names


def choose_report_project(page, typed, project):
    box = page.get_by_role("combobox", name="Project")
    box.fill(typed)
    page.get_by_role("listbox").get_by_role("option", name=project).click()
    expect(page.locator("[data-role=project-chips]")).to_contain_text(project)
    page.get_by_role("button", name="Apply").click()
