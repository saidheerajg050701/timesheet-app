"""Who viewed pay: one row per page or file that shows it (Change 16, D-202)."""

import io
import re
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import get_resolver, reverse
from django.urls.resolvers import URLResolver

from apps.audit.models import AppendOnlyError, AuditLog, PayView
from apps.audit.services import pay_views
from apps.compensation.services.pay import add_pay
from apps.payroll.models import PayrollWeek
from apps.payroll.services.register import finalize
from tests.factories import owner_rights
from tests.payroll.integration import test_payroll_register as register_tests

pytestmark = pytest.mark.django_db(databases=["default", "payroll"])

NOW = datetime(2026, 10, 21, 10, 0, tzinfo=ZoneInfo("America/Chicago"))  # fixed_now
PERIOD, END = date(2026, 9, 27), date(2026, 10, 10)
SALARY, RATE = "91234.56", "43.86"
# Admin → Payroll weeks: nothing can be added or deleted, and the history names no hours.
NO_DATA = {f"payroll_payrollweek_{page}" for page in ("add", "delete", "history")}
AMOUNTS = re.compile(rb"91,?234\.56|43\.86")
company = register_tests.company  # approve people's periods (fixture)


@pytest.fixture
def paid(org, company, project, fixed_now):
    """DEV1 has a salary, approved project hours and a place in a finalized register."""
    add_pay(
        org.hr, org.dev1, "SALARIED", Decimal(SALARY), Decimal(RATE), date(2026, 1, 1),
        today=NOW.date(),
    )  # fmt: skip
    company.approve(org.dev1)
    company.rest()
    finalize(PERIOD, system_actor="test", now=NOW)
    return org


def text_of(response):
    """What a page or file shows; an Excel file unpacked."""
    body = b"".join(response.streaming_content) if response.streaming else response.content
    if body[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(body)) as book:
            return b"".join(book.read(name) for name in book.namelist())
    return body


def admin_url(name, *args):
    return reverse(f"admin:directory_employee_{name}", args=args)


def recorded(org):
    """(who may open it, what is recorded, address) for every page and file D-202 names."""
    What = PayView.What
    last = f"?period=custom&from={PERIOD}&to={END}"
    pay_row = AuditLog.objects.get(entity_type="Pay", action="CREATE")
    return [
        (org.hr, What.EMPLOYEE, admin_url("change", org.dev1.pk)),
        (org.hr, What.PAY, admin_url("pay", org.dev1.pk)),
        (org.hr, What.PAY_EXPORT, admin_url("pay_export")),
        (org.hr, What.AUDIT, reverse("admin:audit_auditlog_change", args=[pay_row.pk])),
        (org.manager, What.BUDGET, reverse("project_budget") + last),
        (org.manager, What.BUDGET_XLSX, reverse("project_budget_xlsx") + last),
        (org.manager, What.BUDGET_CSV, reverse("project_budget_csv") + last),
        (org.payroll, What.REGISTER, reverse("payroll_period", args=[PERIOD])),
        (org.payroll, What.REGISTER_CSV, reverse("payroll_register_csv", args=[PERIOD])),
        (org.payroll, What.DETAIL_CSV, reverse("payroll_detail_csv", args=[PERIOD])),
        (org.payroll, What.REGISTERS_CSV, reverse("payroll_registers_csv")),
        (org.payroll, What.BATCH_CSV, reverse("payroll_batch_csv", args=["EXP-0001"])),
        (org.payroll, What.PENDING_CSV, reverse("payroll_pending_csv")),
        (org.hr, What.RECORDS, reverse("admin:payroll_payrollweek_changelist")),
    ]


def test_every_view_of_pay_leaves_one_row(paid, login_as):
    """T-401: each page that shows pay, costs or a register, and each such download, leaves exactly
    one row: who, when, what and whose — one employee, or the people, projects and period —
    and never an amount; opening it again leaves another (D-202)."""
    org = paid
    for person, what, url in recorded(org):
        client = login_as(person)
        for times in (1, 2):
            assert client.get(url).status_code == 200, url
            rows = PayView.objects.filter(what=what)
            assert rows.count() == times, (what, times)
            assert PayView.objects.count() == times
        row = rows.latest("pk")
        assert (row.viewer, row.viewed_at) == (person, NOW)
        one = what in ("EMPLOYEE", "PAY", "AUDIT")
        assert row.employee == (org.dev1 if one else None) and bool(row.people) == (not one)
        dated = what in ("REGISTER", "REGISTER_CSV", "DETAIL_CSV", "REGISTERS_CSV", "PENDING_CSV")
        if dated or what.startswith("BUDGET"):
            assert (row.period_start, row.period_end) == (PERIOD, END), what
        assert not AMOUNTS.search(str(PayView.objects.values()).encode())
        with owner_rights():  # the app login may never delete one (D-208)
            PayView.objects.all()._raw_delete("default")  # the next address starts at none
    upload = SimpleUploadedFile(
        "pay.csv",
        b"employee_code,pay_type,annual_salary,hourly_rate,effective_from\n"
        b"DEV2,HOURLY,,43.86,2026-01-01\n",
    )
    page = login_as(org.hr).post(admin_url("pay_import"), {"file": upload})
    assert page.status_code == 200 and "payload" in page.content.decode()
    row = PayView.objects.get()
    assert (row.what, row.people) == ("PAY_IMPORT", "1 row(s) of an uploaded file")


def test_no_page_shows_pay_without_a_row(paid, login_as):
    """T-402: walks every address of the app and the Admin as HR, a manager and payroll: whatever
    page or file holds the salary or the hourly rate has left a row, so a new page can't show
    pay unnoticed; and every payroll, pay and budget address either records or is listed here
    as showing none (D-202)."""
    org = paid
    samples = {"period": PERIOD, "week": PERIOD, "batch": "EXP-0001", "employee_code": "DEV1"}

    def first_pk(route):
        found = re.match(r"admin/(\w+)/(\w+)/", route)
        model = found and apps.all_models.get(found[1], {}).get(found[2])
        if model is None or model._meta.label == "directory.Employee":
            return org.dev1.pk
        row = model.objects.filter(entity_type="Pay").first() if found[2] == "auditlog" else None
        row = row or model._default_manager.first()
        return row.pk if row else 0

    def addresses(patterns, prefix=""):
        for pattern in patterns:
            route = prefix + str(pattern.pattern)
            values = {**samples, "pk": first_pk(route), "object_id": first_pk(route)}
            if isinstance(pattern, URLResolver):
                yield from addresses(pattern.url_patterns, route)
            elif "^" not in route and "(?P" not in route:
                found = re.sub(
                    r"<(?:\w+:)?(\w+)>", lambda m, v=values: str(v.get(m[1], "x")), route
                )
                yield "/" + found, pattern.name

    showing = set()
    last = f"?period=custom&from={PERIOD}&to={END}"
    walk = list(addresses(get_resolver().url_patterns))
    assert len(walk) > 140
    for person in (org.hr, org.manager, org.payroll):
        client = login_as(person)
        for address, name in walk:
            if name in ("logout", "view_on_site"):
                continue
            before = PayView.objects.count()
            response = client.get(address + (last if "/reports/" in address else ""))
            if AMOUNTS.search(text_of(response)):
                assert PayView.objects.count() == before + 1, address
                showing.add(name)
    assert showing == {
        "directory_employee_change", "directory_employee_pay", "directory_employee_pay_export",
        "audit_auditlog_change", "project_budget", "project_budget_xlsx", "project_budget_csv",
    }  # fmt: skip

    recorded_names = {
        get_resolver().resolve(url.split("?")[0]).url_name for *_, url in recorded(org)
    } | {"payroll_payrollweek_change"}  # T-405
    without = {  # hours totals and names of who is pending; actions; a form
        "payroll", "payroll_pending", "payroll_corrections", "payroll_finalize",
        "payroll_register_paid", "directory_employee_pay_import",
    }  # fmt: skip
    about_pay = re.compile(r"payroll|project_budget|directory_employee_pay")
    named = {name for _, name in walk if name and about_pay.match(name)}
    assert len(named) > 20
    assert named <= recorded_names | without | NO_DATA, named - recorded_names - without


def test_refused_people_see_nothing_and_leave_no_row(paid, login_as, monkeypatch):
    """T-403: someone who may not see a page gets 403 and leaves no row; when the row can't be
    written, the page or file isn't shown either (D-202)."""
    org = paid
    for _, what, url in recorded(org):
        assert login_as(org.dev1).get(url).status_code == 403, what
    for url in (admin_url("pay", org.dev1.pk), reverse("payroll_period", args=[PERIOD])):
        assert login_as(org.manager).get(url).status_code == 403
    assert not PayView.objects.exists()

    def broken(*args, **kwargs):
        raise RuntimeError("the row can't be written")

    monkeypatch.setattr(pay_views.PayView.objects, "create", broken, raising=False)
    monkeypatch.setattr(type(PayView.objects), "create", broken)
    for person, what, url in recorded(org):
        client = login_as(person)
        client.raise_request_exception = False
        response = client.get(url)
        assert response.status_code == 500 and not AMOUNTS.search(response.content), what


def test_the_record_is_append_only_and_for_hr(paid, login_as):
    """T-404: the rows can't be changed or deleted, one by one or in bulk; Admin → Pay views shows
    them to HR admins only, with filters by person, what and date and a search by employee,
    and offers no change; looking at the list leaves no row (D-202)."""
    org = paid
    for person, _, url in recorded(org):
        login_as(person).get(url)
    total = PayView.objects.count()
    row = PayView.objects.first()
    row.people = "Nobody"
    for attempt in (
        row.save, row.delete, PayView.objects.all().delete,
        lambda: PayView.objects.update(people=""),
        lambda: PayView.objects.bulk_update([row], ["people"]),
    ):  # fmt: skip
        with pytest.raises(AppendOnlyError):
            attempt()

    listing = reverse("admin:audit_payview_changelist")
    for person in (org.manager, org.payroll, org.dev1):
        assert login_as(person).get(listing).status_code == 403
    hr = login_as(org.hr)
    html = hr.get(listing).content.decode()
    assert "Project budget – Excel" in html and "Own team, direct and below" in html
    assert "Sept. 27, 2026" in html or "Sep 27, 2026 – Oct 10, 2026" in html

    def count(**query):
        return hr.get(listing, query).context["cl"].result_count

    assert count() == total == 14
    assert count(what__exact="PAY") == 1 and count(viewer__id__exact=org.manager.pk) == 3
    assert count(q="DEV1") == 3 and count(q="Priya") == 3 and count(q="nobody") == 0
    today = {
        "viewed_at__gte": "2026-10-21 00:00:00-05:00",
        "viewed_at__lt": "2026-10-22 00:00:00-05:00",
    }
    assert count(**today) == 14
    for name in ("change", "delete", "add"):
        args = [] if name == "add" else [row.pk]
        url = reverse(f"admin:audit_payview_{name}", args=args)
        assert hr.post(url, {"post": "yes", "people": "x"}).status_code == 403
    assert "delete_selected" not in html
    assert hr.get(reverse("admin:audit_payview_change", args=[row.pk])).status_code == 200
    assert PayView.objects.count() == total


def test_the_scope_says_whose_costs_were_seen(paid, project, login_as):
    """T-405: the Project budget row names the people (own team, direct reports, one manager's
    group, everyone), the projects filtered for and the dates; a register's row its filters;
    an ordinary audit row leaves none (D-202)."""
    org = paid

    def view(person, url, **query):
        before = PayView.objects.count()
        assert login_as(person).get(url, query).status_code == 200
        return PayView.objects.first() if PayView.objects.count() > before else None

    url = reverse("project_budget")
    assert view(org.director, url).people == "Own team, direct and below"
    assert view(org.director, url, scope="direct").people == "Own direct reports"
    group = view(org.hr, url, scope="manager", manager="MANAGER", project=project.code)
    assert group.people == f"The group of {org.manager}" and group.projects == project.code
    assert view(org.hr, url).people == view(org.payroll, url).people == "Everyone"
    dates = view(org.hr, url, period="custom", **{"from": "2026-09-13", "to": "2026-10-10"})
    assert (dates.period_start, dates.period_end) == (date(2026, 9, 13), END)
    register = view(org.payroll, reverse("payroll_period", args=[PERIOD]), employee="DEV1")
    assert register.details == {"filters": {"employee": "DEV1"}, "status": "FINALIZED"}
    assert register.period_end - register.period_start == timedelta(days=13)
    week = PayrollWeek.objects.filter(employee_code="DEV1").first()
    one = view(org.hr, reverse("admin:payroll_payrollweek_change", args=[week.pk]))
    assert (one.employee, one.period_start) == (org.dev1, week.week_start)
    plain = AuditLog.objects.exclude(entity_type="Pay").first()
    assert view(org.hr, reverse("admin:audit_auditlog_change", args=[plain.pk])) is None
