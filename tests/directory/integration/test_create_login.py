""" "Create your login": an employee creates their own login by a link sent to their company
email (Change 19, D-215), and HR hears of a login with a role (D-216)."""

import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.directory.models import AccountLink, ResetRequest, User
from apps.directory.services import invitations, link_requests, self_signup
from apps.directory.services.link_requests import fingerprint
from apps.notifications.models import EmailLog
from tests.factories import EmployeeFactory, UserFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))
PASSWORD = "Long-Enough-Pass-1"
SAME = "If this address belongs to someone who works here, an email is on its way."


@pytest.fixture(autouse=True)
def clock():
    with time_machine.travel(NOW, tick=False) as traveller:
        yield traveller


@pytest.fixture
def sent(mail_on, django_capture_on_commit_callbacks):
    """Run something that sends email after its commit; returns the emails it sent."""

    def run(action, *args, **kwargs):
        before = len(mail_on)
        with django_capture_on_commit_callbacks(execute=True):
            run.result = action(*args, **kwargs)
        return mail_on[before:]

    return run


def ask(client, email, **extra):
    return client.post(reverse("signup"), {"email": email}, **extra)


def address_in(email):
    return re.search(r"http://127\.0\.0\.1:8000(/\S+/)", email.body)[1]


def page_text(response):
    """The page without what changes on every request (the form's security token)."""
    return re.sub(r'value="[^"]{64}"|"X-CSRFToken": "[^"]*"', "", response.content.decode())


def passwords(password=PASSWORD):
    return {"password1": password, "password2": password}


def test_the_same_answer_whatever_was_typed(org, client, sent):
    """T-445: the page answers exactly the same for an employee without a login, an unknown
    address, someone who already has a login, an inactive employee, one whose employment ended,
    another domain and a request over the limit; only the first gets the link and the one with
    a login an email saying so (with "Forgot your password?", no secret); nobody else gets
    anything; every answer takes the set minimum time (D-215)."""
    UserFactory(employee=org.dev2)  # already has a login
    gone = EmployeeFactory(email="former@yourcompany.com", status="INACTIVE")
    ended = EmployeeFactory(email="ended@yourcompany.com", end_date=NOW.date() - timedelta(days=3))
    ended.status = "INACTIVE"
    ended.save()
    EmployeeFactory(email="partner@example.com")

    def answer(email, **extra):
        emails = sent(ask, client, email, **extra)
        return page_text(sent.result), emails

    page, emails = answer(" DEV1@YourCompany.com ")
    assert SAME in page and "60 minutes" in page and "password1" not in page
    (link_email,) = emails
    assert link_email.to == ["dev1@yourcompany.com"]
    assert link_email.subject == "Create your Timesheets login"
    has_page, (has_email,) = answer("dev2@yourcompany.com")
    assert has_page == page and has_email.subject == "You already have a Timesheets login"
    assert "/password/forgot/" in has_email.body and "/signup/" not in has_email.body
    switched_off = UserFactory(employee__email="off@yourcompany.com")
    User.objects.filter(pk=switched_off.pk).update(is_active=False)  # a login that was disabled
    for other in ("nobody@yourcompany.com", gone.email, ended.email, "partner@example.com",
                  "off@yourcompany.com"):  # fmt: skip
        assert answer(other) == (page, []), other
    for _ in range(2):  # the second and third link this hour
        assert len(answer("dev1@yourcompany.com", REMOTE_ADDR="10.9.9.9")[1]) == 1
    assert answer("dev1@yourcompany.com", REMOTE_ADDR="10.0.0.2") == (page, [])  # 3 an hour
    assert EmailLog.objects.filter(kind="LOGIN_LINK").count() == 3

    waits = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(link_requests.time, "sleep", waits.append)
        patch.setattr("django.conf.settings.PASSWORD_RESET_MIN_SECONDS", 1.0)
        started = time.monotonic()
        ask(client, "nobody2@yourcompany.com")
    assert len(waits) == 1 and 1.0 - (time.monotonic() - started) <= waits[0] <= 1.0


def test_the_link_makes_the_login_once_within_an_hour(org, client, sent, clock):
    """T-446: the link is stored only as a hash, works for one hour and once: opening it uses
    nothing (mail programs open links), the password rules apply, the right password makes the
    login and logs in; used, expired or replaced it shows "This link no longer works"; the
    request, the link sent, used and expired are audited, an address of nobody only as a
    fingerprint (D-215, D-197)."""
    (email,) = sent(ask, client, "dev1@yourcompany.com")
    address = address_in(email)
    token = address.rstrip("/").rsplit("/", 1)[1]
    link = AccountLink.objects.get(kind="LOGIN")
    assert link.expires_at == NOW + timedelta(hours=1) and token not in link.token_hash
    assert token not in str(list(AuditLog.objects.values())) + str(list(EmailLog.objects.values()))
    assert client.get(address).url == reverse("signup")
    assert client.get(address).url == reverse("signup")  # opened twice: still unused
    page = client.get(reverse("signup")).content.decode()
    assert "dev1@yourcompany.com" in page and "password1" in page
    weak = client.post(reverse("signup"), passwords("short"))
    assert "at least 12 characters" in weak.content.decode() and not User.objects.exists()
    done = client.post(reverse("signup"), passwords())
    assert done.url == reverse("home") and client.session["_auth_user_id"]
    user = User.objects.get()
    assert user.employee == org.dev1 and user.check_password(PASSWORD)
    created = AuditLog.objects.get(entity_type="User", action="CREATE")
    assert created.after == {"email": user.email, "via": "login link", "roles": []}
    client.logout()
    assert client.get(address).status_code == 410  # used up

    old = address_in(sent(ask, client, "dev2@yourcompany.com")[0])
    new = address_in(sent(ask, client, "dev2@yourcompany.com")[0])
    assert client.get(old).status_code == 410 and client.get(new).status_code == 302
    clock.move_to(NOW + timedelta(hours=1, seconds=1))
    assert client.get(new).status_code == 410  # an hour later
    self_signup.request_login("nobody@yourcompany.com", "10.1.1.1", now=NOW)
    rows = AuditLog.objects.filter(entity_type="LoginRequest").order_by("pk")
    assert [r.after["outcome"] for r in rows] == ["link sent", "link sent", "link sent", "no email"]
    assert rows.last().entity_id == "nobody"
    assert rows.last().after["typed"] == fingerprint("nobody@yourcompany.com")
    assert "nobody@" not in str(list(rows.values()))
    links = [r.after["event"] for r in AuditLog.objects.filter(entity_type="LoginLink")]
    assert links.count("sent") == 3 and "used" in links and "revoked" in links


def test_without_email_nobody_creates_a_login(org, client):
    """T-447: with email switched off the page says creating a login is unavailable here and to
    contact HR, has no form, and a request sent by hand makes no link and no login (D-215)."""
    page = client.get(reverse("signup")).content.decode()
    assert 'id="create-login-unavailable"' in page and "contact HR" in page
    assert 'name="email"' not in page
    ask(client, "dev1@yourcompany.com")
    assert not AccountLink.objects.exists() and not User.objects.exists()


def test_both_pages_share_one_count(org, client, sent):
    """T-448: "Forgot your password?" and "Create your login" count together: three link emails
    an hour to one address and ten requests an hour from one network address, whichever page
    asks (D-215, D-199)."""
    UserFactory(employee=org.dev2)
    for _ in range(2):
        client.post(reverse("forgot_password"), {"email": "dev2@yourcompany.com"})
    assert len(sent(ask, client, "dev2@yourcompany.com")) == 1
    assert sent(ask, client, "dev2@yourcompany.com") == []  # the fourth this hour
    assert ResetRequest.objects.count() == 3
    for number in range(7):
        client.post(reverse("forgot_password"), {"email": f"x{number}@yourcompany.com"})
    assert sent(ask, client, "dev1@yourcompany.com") == []  # the network's eleventh
    assert len(sent(ask, client, "dev1@yourcompany.com", REMOTE_ADDR="10.0.0.3")) == 1


def test_hr_hears_of_a_login_with_a_role(org, client, sent):
    """T-449: when a login is made for someone with the payroll or HR admin role — by the new link
    or by an HR invitation, the same code — every other active HR admin with a login gets an
    email naming the person, the role and how, never pay; a login without a role tells nobody
    (D-216, D-198)."""
    UserFactory(employee=org.hr)
    UserFactory(employee=org.ceo)  # the org's two HR admins have logins

    def notices(email):
        client.get(address_in(email))
        emails = sent(client.post, reverse("signup"), passwords())
        client.logout()
        return [e for e in emails if e.subject.startswith("New Timesheets login")]

    found = notices(sent(ask, client, org.payroll.email)[0])
    assert sorted(e.to[0] for e in found) == sorted([org.ceo.email, org.hr.email])
    body = found[0].body
    assert "Payroll role" in found[0].subject and org.payroll.employee_code in body
    assert "login link" in body and "$" not in body and "salary" not in body.lower()
    assert notices(sent(ask, client, org.dev1.email)[0]) == []  # no role: nobody is told

    org.director.is_admin = True  # an HR admin's own new login: the other admins are told
    org.director.save()
    found = notices(sent(ask, client, org.director.email)[0])
    assert sorted(e.to[0] for e in found) == sorted([org.ceo.email, org.hr.email])

    (invitation,) = sent(invitations.invite, org.hr, org.finance, now=NOW)
    found = notices(invitation)
    assert sorted(e.to[0] for e in found) == sorted([org.ceo.email, org.director.email,
                                                     org.hr.email])  # fmt: skip
    assert "invitation" in found[0].body


def test_create_your_login_is_on_the_login_page(client, mail_on):
    """T-450: the login page offers "Create your login" next to "Forgot your password?", which
    leads to the page asking for the company email (D-215)."""
    page = client.get(reverse("login")).content.decode()
    assert 'id="create-login"' in page and "Forgot your password?" in page
    form = client.get(reverse("signup")).content.decode()
    assert "Create your login" in form and 'name="email"' in form and "password1" not in form
