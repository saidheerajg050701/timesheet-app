"""Browser tests: a login ends by itself — the warning, staying, being logged out, and the hours
that could not be saved (Change 16, D-200); a colleague's wrong passwords (D-201)."""

import re
from datetime import date, timedelta

import pytest
from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import TimeEntry
from tests.e2e.conftest import E2E, THIS_WEEK, log_in, log_in_here
from tests.e2e.helpers import MONDAY, PORTAL, add_row, cell, open_cell, week_url

pytestmark = E2E

TUESDAY = MONDAY + timedelta(days=1)


@pytest.fixture(autouse=True)
def real_times(settings):
    settings.SESSION_IDLE_MINUTES, settings.SESSION_MAX_HOURS = 30, 12


# Asked twice: if the page was just asking by itself, the first answer is still the one to that
# question, from before the clock moved.
ASK = "window.TS.session.check().then(() => window.TS.session.check())"


def later(clock, page, **time):
    """The company's clock moves on; the page asks the server how long its login still lasts, as
    it does by itself every so often."""
    page.evaluate(ASK)  # what was typed so far counts as activity
    clock.shift(timedelta(**time))
    page.evaluate(ASK)


def login_ends(clock, page, **time):
    """later(), past the end of the login: the page leaves for the login page, by itself if it
    asks first, so no answer is waited for on the page being left."""
    page.evaluate(ASK)
    clock.shift(timedelta(**time))
    page.evaluate(f"() => {{ if (window.TS && window.TS.session) {{ {ASK}; }} }}")
    expect(page.locator("#login-ended")).to_be_visible()


def test_warned_then_logged_out(e2e_org, open_as, clock):
    """T-393: E2E after 28 minutes without activity a dialog warns and counts down; "Stay logged
    in" keeps the login; without an answer the login page appears, says why, and leads back to
    the page; the Admin warns, too; near the 12 hours there is no "Stay" (D-200)."""
    page = open_as(e2e_org.dev1)
    page.goto(reverse("requests"))
    dialog = page.get_by_role("alertdialog")
    later(clock, page, minutes=20)
    expect(dialog).to_be_hidden()
    later(clock, page, minutes=8, seconds=30)
    expect(dialog).to_be_visible()
    expect(dialog).to_contain_text("You will be logged out in 1:", use_inner_text=True)
    dialog.get_by_role("button", name="Stay logged in").click()
    expect(dialog).to_be_hidden()
    later(clock, page, minutes=20)
    expect(dialog).to_be_hidden()  # the 30 minutes started again

    later(clock, page, minutes=9)
    expect(dialog).to_be_visible()
    login_ends(clock, page, minutes=2)
    expect(page).to_have_url(re.compile(r"/login/\?next=/requests/$"))
    expect(page.locator("#login-ended")).to_contain_text("30 minutes without activity")
    log_in_here(page, e2e_org.dev1.email)
    expect(page.get_by_role("heading", level=1)).to_have_text("My change requests")

    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_changelist"))
    later(clock, hr, minutes=29)
    expect(hr.get_by_role("alertdialog")).to_be_visible()
    hr.get_by_role("button", name="Stay logged in").click()
    expect(hr.get_by_role("alertdialog")).to_be_hidden()
    for _ in range(24):  # busy all day
        clock.shift(timedelta(minutes=28))
        hr.goto(reverse("admin:index"))
    later(clock, hr, minutes=18)  # 11 h 59 min
    expect(hr.get_by_role("alertdialog")).to_contain_text("at most 12 hours")
    expect(hr.get_by_role("button", name="Stay logged in")).to_be_hidden()


def test_hours_are_not_lost_when_the_login_ends(e2e_org, open_as, clock):
    """T-394: E2E before the login ends the open week saves itself; a half-typed time, which
    can't be saved, is offered back after the same person logs in again — Restore puts it in
    the grid as typed, Discard removes it — and is gone when someone else logs in (D-200)."""
    page = open_as(e2e_org.dev1)
    page.goto(week_url(THIS_WEEK))
    note = page.locator("#autosave-note")
    add_row(page, "Project work", "I-001 Customer Portal")
    expect(note).to_contain_text("Saved at")  # the new row, still empty; the next one is Monday's
    panel = open_cell(page, PORTAL, MONDAY)
    panel.get_by_label("Start").fill("09:00")
    panel.get_by_label("End").fill("12:00")  # complete, but the box is still open
    later(clock, page, minutes=29)
    expect(page.get_by_role("alertdialog")).to_be_visible()
    expect(note).to_contain_text("Saved at")
    assert TimeEntry.objects.get().minutes == 180
    page.get_by_role("button", name="Stay logged in").click()
    panel.get_by_role("button", name="Done").click()

    def half_typed(day):
        box = open_cell(page, PORTAL, day)
        box.get_by_label("Start").fill("13:00")
        box.get_by_role("button", name="Done").click()
        # The week tries to save itself now. Only then the clock moves: a save still on its way
        # would reach the server 29 minutes "later" and count as activity there.
        expect(note).to_contain_text("Could not save")
        later(clock, page, minutes=29)
        expect(page.get_by_role("alertdialog")).to_be_visible()
        expect(note).to_contain_text("Could not save")  # nor with the warning
        login_ends(clock, page, minutes=2)

    half_typed(TUESDAY)
    log_in_here(page, e2e_org.dev1.email)
    offer = page.locator("[data-role=kept-hours]")
    expect(offer).to_be_visible()
    expect(cell(page, PORTAL, MONDAY)).to_have_text("3.00")
    page.get_by_role("button", name="Restore them").click()
    expect(page.get_by_text("Your hours are back.")).to_be_visible()
    expect(offer).to_be_hidden()
    box = open_cell(page, PORTAL, TUESDAY)
    expect(box.get_by_label("Start").first).to_have_value("13:00")
    box.get_by_label("End").first.fill("15:00")
    box.get_by_role("button", name="Done").click()
    expect(note).to_contain_text("Saved at")
    assert sorted(TimeEntry.objects.values_list("work_date", "minutes")) == [
        (MONDAY, 180), (TUESDAY, 120),
    ]  # fmt: skip

    half_typed(MONDAY + timedelta(days=2))
    log_in_here(page, e2e_org.dev2.email)
    expect(page.locator("#who-am-i")).to_contain_text("Sara Ng")
    expect(offer).to_be_hidden()
    assert page.evaluate("sessionStorage.getItem('ts-kept-hours')") is None
    assert date(2026, 10, 18) == THIS_WEEK


def test_a_colleague_cannot_lock_me_out(e2e_org, open_as, anonymous):
    """T-395: E2E five wrong passwords typed in a colleague's browser lock the login there, from
    the same network address; the person's own browser still logs in (D-201)."""
    mine = open_as(e2e_org.dev1)
    mine.locator("#who-am-i").click()
    mine.get_by_role("button", name="Log out").click()
    for _ in range(5):
        log_in(anonymous, e2e_org.dev1.email, "Wrong-Password-1")
    expect(anonymous.get_by_role("heading", name="Login locked")).to_be_visible()
    log_in_here(mine, e2e_org.dev1.email)
    expect(mine.locator("#who-am-i")).to_contain_text("John Kim")
