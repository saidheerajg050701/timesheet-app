"""Browser tests: sign-up and pages people may not open."""

import re

from django.urls import reverse
from playwright.sync_api import expect

from apps.timesheets.models import PeriodApproval
from tests.e2e.conftest import E2E
from tests.e2e.helpers import (
    NEW_PASSWORD,
)

pytestmark = E2E


def link_in(email):
    """The one-time link in an email, without the site's address (SITE_URL)."""
    return re.search(r"http://127\.0\.0\.1:8000(/\S+/)", email.body)[1]


def test_signup_refused_then_accepted(e2e_org, anonymous, open_as, mail_on):
    """T-146: E2E sign-up is refused without an invitation; HR sends one from the person's Admin
    page, and the link in the email leads to choosing a password and into the app (D-198)."""
    page = anonymous
    page.goto("/signup/")
    expect(page.get_by_text("Ask HR to send your invitation")).to_be_visible()
    expect(page.get_by_label("Password")).to_have_count(0)

    hr = open_as(e2e_org.hr)
    hr.goto(reverse("admin:directory_employee_change", args=[e2e_org.candidate.pk]))
    hr.get_by_role("link", name="Send invitation").click()
    hr.get_by_role("button", name="Send invitation").click()
    expect(hr.get_by_text("Sent 1 invitation(s).")).to_be_visible()
    expect(hr.locator("#result_list")).to_contain_text("Pending")
    (email,) = mail_on
    assert email.to == ["qa1@yourcompany.com"]

    page.goto(link_in(email))
    expect(page).to_have_url(re.compile("/signup/$"))  # the secret is out of the address
    expect(page.locator("#signup-email")).to_have_text("qa1@yourcompany.com")
    page.get_by_label("Password", exact=True).fill(NEW_PASSWORD)
    page.get_by_label("Confirm password").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Sign up").click()
    expect(page.get_by_text("Welcome, Ravi! Your account is ready.")).to_be_visible()
    expect(page.locator("#who-am-i")).to_contain_text("Ravi Kumar")  # the top bar's user menu
    expect(page.locator("#who-am-i")).to_contain_text("QA1")
    hr.reload()
    expect(hr.locator("#result_list")).to_contain_text("Used")


def test_forgot_password(e2e_org, anonymous, open_as, mail_on):
    """T-392: E2E "Forgot your password?": the link in the email leads to a new password; the
    person is logged out in the other browser and logs in with the new one (D-199)."""
    elsewhere = open_as(e2e_org.dev1)
    page = anonymous
    page.goto("/login/")
    page.get_by_role("link", name="Forgot your password?").click()
    page.get_by_label("Email").fill("dev1@yourcompany.com")
    page.get_by_role("button", name="Send me a link").click()
    expect(page.locator("#reset-asked")).to_be_visible()
    (email,) = mail_on
    page.goto(link_in(email))
    page.get_by_label("Password", exact=True).fill(NEW_PASSWORD)
    page.get_by_label("Confirm password").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Change password").click()
    expect(page.get_by_text("Your password was changed.")).to_be_visible()
    elsewhere.locator("#main-menu").get_by_role("link", name="Requests", exact=True).click()
    expect(elsewhere.get_by_role("button", name="Log in")).to_be_visible()
    page.get_by_label("Email").fill("dev1@yourcompany.com")
    page.get_by_label("Password").fill(NEW_PASSWORD)
    page.get_by_role("button", name="Log in").click()
    expect(page.locator("#who-am-i")).to_contain_text("John Kim")
    page.goto(link_in(email))
    expect(page.locator("#link-ended")).to_be_visible()


def test_forbidden_pages(e2e_org, open_as):
    """T-155: E2E 403 pages for an employee, a payroll-only user and a manager outside a tree."""
    cases = {
        e2e_org.dev1: ["/team/", "/approvals/", "/payroll/", "/admin/"],
        e2e_org.payroll: ["/team/", "/approvals/"],
        e2e_org.manager: [reverse("team_member", args=["OPS1"])],
    }
    for person, urls in cases.items():
        page = open_as(person)
        for url in urls:
            response = page.goto(url)
            assert response.status == 403, (person, url)
            expect(page.get_by_role("heading", name="Not allowed")).to_be_visible()
    assert not PeriodApproval.objects.exists()
