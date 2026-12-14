from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods

from apps.directory.forms import (
    ForgotPasswordForm,
    LoginForm,
    NewPasswordForm,
    ProfilePasswordForm,
)
from apps.directory.models import AccountLink
from apps.directory.services import (
    invitations,
    links,
    lockout,
    palette,
    password_reset,
    self_signup,
    sessions,
)
from apps.directory.services import styleguide as styleguide_service
from apps.directory.services.accounts import change_password
from apps.directory.services.client_address import client_address
from apps.directory.services.permissions import admin_required


class LoginView(auth_views.LoginView):
    form_class = LoginForm
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        reason = self.request.COOKIES.get(sessions.ENDED_COOKIE, "")
        return super().get_context_data(ended=sessions.ended_message(reason), **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        return _logged_in(self.request, response, form.get_user())


def _logged_in(request, response, user):
    """After every login: this browser is known from now on (D-201), and the note about why the
    last login ended is done (D-200)."""
    lockout.remember_browser(request, response, user)
    response.delete_cookie(sessions.ENDED_COOKIE, samesite="Lax")
    return response


class LogoutView(auth_views.LogoutView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        messages.info(request, "You have been logged out.")
        return response


@login_not_required
def admin_login(request):
    """Send /admin/login/ to the one app login page; logged-in non-admins get 403."""
    if request.user.is_authenticated:
        raise PermissionDenied("Only directory admins can open the admin site.")
    return redirect_to_login(request.GET.get("next") or reverse("admin:index"))


# --- one-time links: create your login, invitations, forgot password (D-197–D-199, D-215) ----

INVITATION_KEY, RESET_KEY = "invitation", "password_reset"  # session: the link's hash
# The links that make a login: the one asked for on "Create your login" (D-215), and an HR
# invitation (D-198). Both open the same password page.
SIGNUP_KINDS = (AccountLink.Kind.LOGIN, AccountLink.Kind.INVITATION)


def _valid_link(kinds, hashed, now):
    return next((link for kind in kinds if (link := links.find_valid(kind, hashed, now))), None)


def _take_link(request, kinds, key, token, page):
    """The address in the email. The secret is taken out of it at once: the person goes on at
    `page`, whose address holds nothing. Only setting the password uses the link up, so a mail
    program that opens it first does no harm."""
    hashed = links.hash_of(token)
    if _valid_link(kinds, hashed, timezone.now()) is None:
        return render(request, "registration/link_ended.html", {"kind": kinds[0]}, status=410)
    request.session[key] = hashed
    return redirect(page)


@login_not_required
@require_GET
def signup_link(request, token):
    if request.user.is_authenticated:
        messages.warning(
            request,
            f"You are logged in as {request.user.email}. Log out first, then open the "
            "invitation again.",
        )
        return redirect("home")
    return _take_link(request, SIGNUP_KINDS, INVITATION_KEY, token, "signup")


@login_not_required
def signup(request):
    """Choose a password with a "Create your login" link or an invitation (FR-2, D-198, D-215);
    without a link, "Create your login" asks for the company email."""
    if request.user.is_authenticated:
        return redirect("home")
    hashed = request.session.get(INVITATION_KEY)
    link = _valid_link(SIGNUP_KINDS, hashed, timezone.now())
    if link is None:
        if hashed:
            kind = AccountLink.Kind.LOGIN
            return render(request, "registration/link_ended.html", {"kind": kind}, status=410)
        return create_login(request)
    kind = link.kind
    form = NewPasswordForm(link.employee, request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = invitations.accept(link, form.cleaned_data["password1"], now=timezone.now())
        if user is None:
            return render(request, "registration/link_ended.html", {"kind": kind}, status=410)
        request.session.pop(INVITATION_KEY, None)
        login(request, user, backend="apps.directory.backends.EmployeeBackend")
        messages.success(request, f"Welcome, {user.employee.first_name}! Your account is ready.")
        return _logged_in(request, redirect("home"), user)
    return render(request, "registration/signup.html", {"form": form, "employee": link.employee})


def create_login(request):
    """ "Create your login" (D-215): the company email in, the same answer out, whoever asks for
    whatever address. Without email nobody can create a login here."""
    form = ForgotPasswordForm(request.POST or None)
    sent = request.method == "POST" and form.is_valid()
    if sent:
        self_signup.request_login(
            form.cleaned_data["email"], client_address(request), now=timezone.now()
        )
    return render(
        request,
        "registration/create_login.html",
        {
            "form": form,
            "sent": sent,
            "unavailable": bool(self_signup.unavailable()),
            "minutes": int(self_signup.LIFETIME.total_seconds() // 60),
        },
    )


@login_not_required
def forgot_password(request):
    """Ask for a reset link (D-199). The answer is the same whoever asks for whatever address."""
    form = ForgotPasswordForm(request.POST or None)
    sent = request.method == "POST" and form.is_valid()
    if sent:
        password_reset.request_reset(
            form.cleaned_data["email"], client_address(request), now=timezone.now()
        )
    return render(
        request,
        "registration/forgot_password.html",
        {
            "form": form,
            "sent": sent,
            "email_off": bool(invitations.email_problem()),
            "minutes": settings.PASSWORD_RESET_MINUTES,
        },
    )


@login_not_required
@require_GET
def reset_link(request, token):
    return _take_link(request, (AccountLink.Kind.RESET,), RESET_KEY, token, "reset_password")


@login_not_required
def reset_password(request):
    """Choose a new password with a reset link, then log in with it (D-199)."""
    kind = AccountLink.Kind.RESET
    link = links.find_valid(kind, request.session.get(RESET_KEY), timezone.now())
    if link is None:
        return render(request, "registration/link_ended.html", {"kind": kind}, status=410)
    form = NewPasswordForm(link.employee, request.POST or None)
    if request.method == "POST" and form.is_valid():
        if not password_reset.set_password(
            link, form.cleaned_data["password1"], now=timezone.now()
        ):
            return render(request, "registration/link_ended.html", {"kind": kind}, status=410)
        request.session.pop(RESET_KEY, None)
        messages.success(request, "Your password was changed. Log in with the new one.")
        return redirect("login")
    return render(request, "registration/reset_password.html", {"form": form})


@require_http_methods(["GET", "POST"])
def session(request):
    """How long this login still lasts, for js/session.js (D-200). GET only asks; POST says the
    person is active (the middleware does the counting)."""
    left = sessions.left(request.session, timezone.now())
    return JsonResponse({"idle": left.idle, "limit": left.limit, "warn": sessions.warn_seconds()})


def profile(request):
    """Directory details, read-only (FR-4), and a password change that keeps you logged in."""
    form = ProfilePasswordForm(request.user, request.POST or None)
    if request.method == "POST" and form.is_valid():
        change_password(request.user, form.cleaned_data["new_password1"])
        update_session_auth_hash(request, request.user)
        messages.success(request, "Your password was changed.")
        return redirect("profile")
    return render(request, "directory/profile.html", {"form": form})


@admin_required
def styleguide(request):
    """Every colour, type size, icon, component and status badge, in light and dark: the
    reference for future work (D-176). Admins only."""
    return render(request, "styleguide.html", styleguide_service.context())


@require_GET
def palette_search(request):
    """The command palette's results (D-185), as a piece of HTML: pages, own weeks, projects
    and people — only links to pages this person may already open (services/palette.py)."""
    text = request.GET.get("q", "")[:80]
    groups = palette.search(request.user.employee, text, timezone.now())
    return render(request, "includes/palette_results.html", {"groups": groups, "q": text.strip()})
