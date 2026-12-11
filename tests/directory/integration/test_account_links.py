"""Invitations and "Forgot your password?": one-time links by email (Change 16, D-197–D-199)."""

import io
import logging
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import time_machine
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.directory.models import AccountLink, Employee, ResetRequest, User
from apps.directory.services import invitations, links, password_reset
from apps.notifications.models import EmailLog
from tests.factories import TEST_PASSWORD, EmployeeFactory, UserFactory

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))
NEW_PASSWORD = "Long-Enough-Pass-1"
INVITATION, RESET = AccountLink.Kind.INVITATION, AccountLink.Kind.RESET
LIST = "admin:directory_invitation_changelist"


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


def address_in(email):
    return re.search(r"http://127\.0\.0\.1:8000(/\S+/)", email.body)[1]


def events(entity):
    rows = AuditLog.objects.filter(entity_type=entity).order_by("pk")
    return [(r.actor.employee_code if r.actor else r.system_actor, r.after["event"]) for r in rows]


def passwords(password=NEW_PASSWORD):
    return {"password1": password, "password2": password}


def make(employee, kind=INVITATION, **lifetime):
    return links.issue(
        kind, employee, lifetime=timedelta(**(lifetime or {"days": 7})), now=timezone.now(),
        system_actor="test",
    )  # fmt: skip


# --- the links ----------------------------------------------------------------------------


def test_a_link_works_once_for_its_person_until_it_expires(org, clock):
    """T-375: only a hash of the link's secret is stored; the link works once, until it expires,
    for its own purpose; it ends when it is used, revoked or replaced, or when the person is
    inactive or has another address; a person has one open link at most (D-197)."""
    link, token = make(org.dev1)
    stored = AccountLink.objects.values().get()
    assert token not in str(stored) and stored["token_hash"] == links.hash_of(token)

    def valid(kind=INVITATION, text=token):
        return links.find_valid(kind, links.hash_of(text), timezone.now()) is not None

    assert valid() and valid()  # looking doesn't use it up
    assert not valid(RESET) and not valid(text="something-else") and not valid(text="")
    clock.move_to(NOW + timedelta(days=7, seconds=-1))
    assert valid()
    clock.move_to(NOW + timedelta(days=7))
    assert not valid()
    assert links.use(link, now=timezone.now()) is False
    clock.move_to(NOW)

    org.dev1.email = "john.new@yourcompany.com"
    org.dev1.save()
    assert not valid()
    org.dev1.email = link.email
    org.dev1.save()
    Employee.objects.filter(pk=org.dev1.pk).update(status="INACTIVE")
    assert not valid()
    Employee.objects.filter(pk=org.dev1.pk).update(status="ACTIVE")
    assert valid()

    _, newer = make(org.dev1)
    assert not valid() and valid(text=newer)  # replaced
    with pytest.raises(IntegrityError), transaction.atomic():
        AccountLink.objects.create(
            kind=INVITATION, employee=org.dev1, email="x", token_hash="y", created_at=NOW,
            expires_at=NOW,
        )  # fmt: skip
    link = links.find_valid(INVITATION, links.hash_of(newer), NOW)
    assert links.use(link, now=NOW) is True and links.use(link, now=NOW) is False
    assert not valid(text=newer)


# --- invitations ----------------------------------------------------------------------------


def test_hr_invites_one_person(org, login_as, sent):
    """T-376: an HR admin sends one person an invitation from their Admin page; the email goes to
    that address with the link and the expiry, without role or pay; the send is audited without
    the link; nobody else can send one, and people who can't have an account are refused with
    the reason (D-198)."""
    url = reverse("admin:directory_employee_invite", args=[org.dev1.pk])
    for person in (org.dev2, org.manager, org.payroll):
        assert login_as(person).post(url).status_code == 403
    assert Client().post(url).status_code == 302 and not AccountLink.objects.exists()

    hr = login_as(org.hr)
    assert "dev1@yourcompany.com" in hr.get(url).content.decode()
    (email,) = sent(hr.post, url)
    assert email.to == ["dev1@yourcompany.com"] and "invitation" in email.subject.lower()
    address = address_in(email)
    html = email.alternatives[0][0]
    for text in (email.body, html):
        assert address in text and "Wed Oct 28, 2026, 10:00 AM CDT" in text
        assert not re.search(r"(?i)admin|payroll|manager|role|salary|rate\b|\$", text)
    token = address.rstrip("/").rsplit("/", 1)[1]
    assert token not in str(list(AuditLog.objects.values())) + str(list(EmailLog.objects.values()))
    row = AuditLog.objects.get(entity_type="Invitation")
    assert (row.actor, row.entity_id, row.after["event"]) == (org.hr, "DEV1", "sent")
    assert EmailLog.objects.get().kind == "INVITATION"

    former = EmployeeFactory(email="former@yourcompany.com", status="INACTIVE")
    outside = EmployeeFactory(email="partner@example.com")
    for person, why in (
        (former, "not an active employee"),
        (outside, "Not a company address"),
        (org.hr, "already exists"),
    ):
        page = hr.get(reverse("admin:directory_employee_invite", args=[person.pk]))
        html = page.content.decode()
        assert why in html and 'value="Send invitation"' not in html
        with pytest.raises(ValidationError, match=why):
            invitations.invite(org.hr, person, now=NOW)
    assert AccountLink.objects.count() == 1


def test_invitations_need_email(org, login_as, settings):
    """T-377: while email is off, or the mail server is one the safety rule refuses, no
    invitation is made and HR reads why (D-175, D-198)."""
    hr = login_as(org.hr)
    url = reverse("admin:directory_employee_invite", args=[org.dev1.pk])
    assert "Email is off" in hr.get(url).content.decode()
    assert "Email is off" in hr.post(url, follow=True).content.decode()
    settings.NOTIFICATIONS_ENABLED = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST = "mail.example.com"
    assert "is not this Mac" in hr.get(url).content.decode()
    with pytest.raises(ValidationError, match="is not this Mac"):
        invitations.invite(org.hr, org.dev1, now=NOW)
    assert not AccountLink.objects.exists()


def test_the_invitation_makes_the_account(org, client, sent):
    """T-378: opening the link leads to a page whose address holds no secret and doesn't use it
    up; choosing a password makes the account with the rights of the employee record, logs in
    and ends the link; it can't be used a second time; the use is audited (D-198)."""
    (email,) = sent(invitations.invite, org.hr, org.dev1, now=NOW)
    address = address_in(email)
    for visitor in (Client(), Client()):  # a mail scanner opens it, too
        answer = visitor.get(address)
        assert answer.status_code == 302 and answer.url == "/signup/"
    assert client.get(address, follow=True).status_code == 200
    assert client.post(reverse("signup"), passwords()).url == reverse("home")
    user = User.objects.get()
    assert user.employee == org.dev1 and not user.is_staff and user.check_password(NEW_PASSWORD)
    assert client.session["_auth_user_id"] == str(user.pk)
    assert events("Invitation") == [("HR", "sent"), ("DEV1", "used")]

    late = Client()
    assert late.get(address).status_code == 410
    assert "no longer works" in late.get(address).content.decode()
    assert visitor.post(reverse("signup"), passwords("Other-Enough-Pass-2")).status_code == 410
    assert User.objects.count() == 1 and User.objects.get().check_password(NEW_PASSWORD)


def test_resend_revoke_and_the_list(org, login_as, sent, clock):
    """T-379: Admin → Invitations lists pending, used, expired and revoked ones for HR admins
    only, never the link; Send again ends the old link; Revoke ends an open one only; expiry is
    recorded once, with the time it expired; all audited (D-198)."""
    (first,) = sent(invitations.invite, org.hr, org.dev1, now=NOW)
    sent(invitations.invite, org.hr, org.dev2, now=NOW)
    sent(invitations.invite, org.hr, org.ops1, now=NOW)
    for person in (org.manager, org.payroll):
        assert login_as(person).get(reverse(LIST)).status_code == 403
    hr = login_as(org.hr)
    one, two, three = AccountLink.objects.order_by("pk")

    def act(action, *chosen):
        data = {"action": action, "_selected_action": [link.pk for link in chosen]}
        return sent(hr.post, reverse(LIST), data, follow=True)

    (again,) = act("send_again", one)
    assert again.to == ["dev1@yourcompany.com"] and address_in(again) != address_in(first)
    assert Client().get(address_in(first)).status_code == 410
    assert Client().get(address_in(again)).status_code == 302
    assert act("revoke", two) == []
    assert "Revoked 1 invitation(s)." in sent.result.content.decode()
    act("revoke", two)
    assert "None of them was still pending." in sent.result.content.decode()

    clock.move_to(NOW + timedelta(days=8))
    hr = login_as(org.hr)  # the login of eight days ago has ended (D-200)
    for _ in range(2):
        html = hr.get(reverse(LIST)).content.decode()
    assert html.count("Expired") >= 2 and html.count("Revoked") >= 2
    assert three.token_hash not in html
    expired = AuditLog.objects.filter(entity_type="Invitation", after__event="expired")
    assert {r.entity_id for r in expired} == {"DEV1", "OPS1"} and expired.count() == 2
    assert all(r.after["expired_at"].startswith("2026-10-28") for r in expired)
    for state, count in (("Pending", 0), ("Expired", 2), ("Revoked", 2), ("Used", 0)):
        page = hr.get(reverse(LIST), {"state": state})
        assert page.context["cl"].result_count == count, state
    for name in ("add", "delete", "change"):
        args = [] if name == "add" else [three.pk]
        url = reverse(f"admin:directory_invitation_{name}", args=args)
        assert hr.post(url, {"post": "yes"}).status_code == 403


@pytest.mark.django_db(transaction=True)
def test_invite_everyone_without_an_account(org, login_as, mail_on, monkeypatch):
    """T-380: "Invite everyone" shows who gets an invitation, who is already invited and who
    can't have one, then sends one to each — at most a hundred a click — and stops at the first
    email the server refuses, saying how many are left (D-198)."""
    EmployeeFactory(email="partner@example.com", first_name="Pat", last_name="Outside")
    EmployeeFactory(email="former@yourcompany.com", status="INACTIVE")
    invitations.invite(org.hr, org.dev1, now=NOW)
    mail_on.clear()
    hr = login_as(org.hr)
    url = reverse("admin:directory_employee_invite_all")
    html = hr.get(url).content.decode()
    to_invite = html.split('id="to-invite"')[1].split("</ul>")[0]
    assert "dev2@yourcompany.com" in to_invite and "dev1@" not in to_invite
    assert "hr@" not in to_invite and "former@" not in html
    assert "John Kim" in html.split('id="waiting"')[1]
    assert "Pat Outside" in html.split('id="refused"')[1]
    assert mail_on == []

    monkeypatch.setattr(invitations, "BATCH", 3)
    page = hr.post(url, follow=True).content.decode()
    assert len(mail_on) == 3 and "Sent 3 invitation(s)." in page and "5 more to invite" in page
    monkeypatch.undo()

    def refuse(self, *args, **kwargs):
        raise ConnectionRefusedError("no mail server")

    with monkeypatch.context() as patch:
        patch.setattr("django.core.mail.EmailMultiAlternatives.send", refuse)
        page = hr.post(url, follow=True).content.decode()
    assert "no mail server" in page and "4 more to invite" in page
    assert EmailLog.objects.filter(status="FAILED").count() == 1
    assert login_as(org.manager).post(url).status_code == 403


# --- forgot password --------------------------------------------------------------------------


def ask(client, email, **extra):
    return client.post(reverse("forgot_password"), {"email": email}, **extra)


def test_forgot_password_never_tells_who_has_an_account(org, client, sent):
    """T-381: the page answers the same for an account, an unknown address, someone without an
    account, an inactive one and another domain; only the first gets an email; it is audited
    without the link (D-199)."""
    UserFactory(employee=org.dev1)
    former = UserFactory(employee__email="former@yourcompany.com").employee
    former.status = "INACTIVE"
    former.save()
    User.objects.filter(employee=former).update(is_active=True)  # out of step: status decides
    UserFactory(employee__email="partner@example.com")

    def answer(email):
        emails = sent(ask, client, email)
        text = re.sub(r'value="[^"]{64}"|"X-CSRFToken": "[^"]*"', "", sent.result.content.decode())
        return text, emails

    page, emails = answer(" DEV1@yourcompany.com ")
    assert "If this address has an account" in page and len(emails) == 1
    assert emails[0].to == ["dev1@yourcompany.com"]
    for other in (
        "nobody@yourcompany.com", "dev2@yourcompany.com", "former@yourcompany.com",
        "partner@example.com",
    ):  # fmt: skip
        assert answer(other) == (page, []), other
    assert events("PasswordReset") == [("forgot_password", "sent")]
    token = address_in(emails[0]).rstrip("/").rsplit("/", 1)[1]
    assert token not in str(list(AuditLog.objects.values())) + str(list(EmailLog.objects.values()))
    assert "dev1" not in str(list(ResetRequest.objects.values())).lower()


def test_reset_requests_are_limited(org, client, sent, clock, settings):
    """T-382: at most 3 requests an hour for one address and 10 from one network address, also
    for addresses nobody has; over the limit the answer is the same and no email goes out; after
    an hour it works again; each answer takes the set minimum time (D-199)."""
    UserFactory(employee=org.dev1)
    for number in range(5):
        emails = sent(ask, client, org.dev1.email, REMOTE_ADDR="10.0.0.1")
        assert len(emails) == (1 if number < 3 else 0)
        assert "If this address has an account" in sent.result.content.decode()
    for number in range(7):  # 3 counted above + 7 = 10 from this network address
        ask(client, f"nobody{number}@yourcompany.com", REMOTE_ADDR="10.0.0.1")
    UserFactory(employee=org.dev2)
    assert sent(ask, client, org.dev2.email, REMOTE_ADDR="10.0.0.1") == []
    assert len(sent(ask, client, org.dev2.email, REMOTE_ADDR="10.0.0.2")) == 1
    clock.move_to(NOW + timedelta(hours=1, seconds=1))
    assert len(sent(ask, client, org.dev1.email, REMOTE_ADDR="10.0.0.1")) == 1
    clock.move_to(NOW + timedelta(days=2))
    ask(client, "nobody@yourcompany.com")
    assert ResetRequest.objects.count() == 1  # older ones are removed

    waits = []
    settings.PASSWORD_RESET_MIN_SECONDS = 1.0
    pause = pytest.MonkeyPatch()
    pause.setattr(password_reset.time, "sleep", waits.append)
    started = time.monotonic()
    ask(client, "nobody9@yourcompany.com")
    pause.undo()
    assert len(waits) == 1 and 1.0 - (time.monotonic() - started) <= waits[0] <= 1.0


def test_a_reset_ends_other_logins(org, client, sent, clock):
    """T-383: a new password chosen with the link works and the old one doesn't; every other
    login of that person ends, theirs alone; their lockout and a pending forced change are
    cleared; the link works once and for an hour; HR's reset stays (D-199, D-91)."""
    user = UserFactory(employee=org.dev1, must_change_password=False)
    elsewhere, colleague = Client(), Client()
    elsewhere.force_login(user)
    colleague.force_login(UserFactory(employee=org.dev2))
    for _ in range(5):
        client.post(reverse("login"), {"username": user.email, "password": "Wrong-Password-1"})
    User.objects.filter(pk=user.pk).update(must_change_password=True)

    (email,) = sent(ask, client, user.email)
    address = address_in(email)
    assert client.get(address).url == "/password/new/"
    weak = client.post(reverse("reset_password"), passwords("short"))
    assert "at least 12 characters" in weak.content.decode()
    assert client.post(reverse("reset_password"), passwords()).url == reverse("login")
    assert elsewhere.get("/timesheets/").url == "/login/?next=/timesheets/"
    assert colleague.get("/timesheets/").status_code == 200
    user.refresh_from_db()
    assert user.check_password(NEW_PASSWORD) and not user.must_change_password
    assert "_auth_user_id" not in client.session  # logs in with it
    login = {"username": user.email, "password": NEW_PASSWORD}
    assert client.post(reverse("login"), login).status_code == 302
    row = AuditLog.objects.get(entity_type="User")
    assert (row.actor, row.after["via"], row.after["lockout_cleared"]) == (
        org.dev1, "reset link", 1,
    )  # fmt: skip
    assert Client().get(address).status_code == 410
    assert Client().post(reverse("reset_password"), passwords()).status_code == 410

    (email,) = sent(ask, client, user.email)
    clock.move_to(NOW + timedelta(minutes=60))
    assert Client().get(address_in(email)).status_code == 410
    assert TEST_PASSWORD != NEW_PASSWORD


def test_forgot_password_with_email_off(client, settings):
    """Helper check: without email the page says to ask HR, and offers no form."""
    page = client.get(reverse("forgot_password")).content.decode()
    assert 'id="email-off"' in page and 'name="email"' not in page


def test_an_invitation_opened_while_logged_in(org, login_as, sent):
    """Helper check: someone logged in is told to log out first; the link stays good."""
    (email,) = sent(invitations.invite, org.hr, org.dev1, now=NOW)
    page = login_as(org.dev2).get(address_in(email), follow=True).content.decode()
    assert "Log out first" in page
    assert Client().get(address_in(email)).status_code == 302


def test_team_page_offers_hr_the_invitation(org, login_as):
    """T-397: the Team member page of someone without a login account shows HR admins the way to
    invite them; managers don't see it, nor does HR once there is an account (D-198)."""
    url = reverse("team_member", args=["DEV1"])
    invite = reverse("admin:directory_employee_invite", args=[org.dev1.pk])
    assert f'href="{invite}" hx-boost="false"' in login_as(org.hr).get(url).content.decode()
    assert "no login account yet" not in login_as(org.manager).get(url).content.decode()
    UserFactory(employee=org.dev1)
    assert "no login account yet" not in login_as(org.hr).get(url).content.decode()


def test_the_secret_of_a_link_stays_out_of_the_logs(org, client, capsys):
    """T-398: neither the server's line per request nor a logged error shows the secret of an
    invitation or reset link (D-195, D-197)."""
    _, token = make(org.dev1)
    for logger, path in (("django.server", "/signup/"), ("django.request", "/password/new/")):
        chosen = logging.getLogger(logger)
        ours = [h for h in chosen.handlers if type(h) is logging.StreamHandler]
        assert len(ours) == 1
        for handler in ours:
            console = io.StringIO()
            stream = handler.setStream(console)
            try:
                chosen.error('"%s" %s %s', f"GET {path}{token}/ HTTP/1.1", "302", "0")
            finally:
                handler.setStream(stream)
            assert (
                token not in console.getvalue() and f"GET {path}…/ HTTP/1.1" in console.getvalue()
            )


def test_a_link_refused_at_the_last_moment_changes_nothing(org, client, sent, monkeypatch):
    """T-399: when a link ends between opening the page and choosing the password — someone was
    quicker, the person got an account another way, HR changed the address — nothing is made or
    changed and the page says the link no longer works (D-197 – D-199)."""
    invitation, token = make(org.dev1)
    client.get(reverse("signup_link", args=[token]))
    UserFactory(employee=org.dev1)  # e.g. createsuperuser, meanwhile
    assert client.post(reverse("signup"), passwords()).status_code == 410
    assert not User.objects.get().check_password(NEW_PASSWORD)
    invitation.refresh_from_db()
    assert invitation.used_at is None  # both or neither

    reset, token = make(org.dev1, RESET)
    client.get(reverse("reset_link", args=[token]))
    assert links.use(reset, now=NOW)
    monkeypatch.setattr("apps.directory.views.links.find_valid", lambda *args: reset)
    assert client.post(reverse("reset_password"), passwords()).status_code == 410
    assert not User.objects.get().check_password(NEW_PASSWORD)
    monkeypatch.undo()

    waiting, _ = make(org.dev2)
    org.dev2.email = "sara.new@yourcompany.com"
    org.dev2.save()
    links.close_stale(NOW)
    waiting.refresh_from_db()
    assert links.status_of(waiting) == "Revoked" and str(waiting) == "Invitation for DEV2"
    row = AuditLog.objects.filter(entity_id="DEV2").latest("pk")
    assert row.after["reason"] == "the person's email address changed"


@pytest.mark.django_db(transaction=True)
def test_hr_reads_that_an_invitation_could_not_be_sent(org, login_as, mail_on, monkeypatch):
    """T-400: when the mail server refuses the email, HR reads it at once and sees it in the list;
    sending again makes a new link that works (D-198)."""

    def refuse(self, *args, **kwargs):
        raise ConnectionRefusedError("no mail server")

    hr = login_as(org.hr)
    url = reverse("admin:directory_employee_invite", args=[org.dev1.pk])
    with monkeypatch.context() as patch:
        patch.setattr("django.core.mail.EmailMultiAlternatives.send", refuse)
        page = hr.post(url, follow=True).content.decode()
    assert "The email to dev1@yourcompany.com failed" in page and "failed — send again" in page
    assert "Sent 1" not in page and mail_on == []
    assert "Sent 1 invitation(s)." in hr.post(url, follow=True).content.decode()
    assert Client().get(address_in(mail_on[0])).status_code == 302
