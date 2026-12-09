from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.directory.forms import LoginForm, ProfilePasswordForm, SignupForm
from apps.directory.services import palette
from apps.directory.services import styleguide as styleguide_service
from apps.directory.services.accounts import change_password
from apps.directory.services.permissions import admin_required
from apps.directory.services.signup import create_account


class LoginView(auth_views.LoginView):
    form_class = LoginForm
    redirect_authenticated_user = True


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


@login_not_required
def signup(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user, refused = create_account(form.eligibility, form.cleaned_data["password1"])
        if refused:
            form.add_error("email", refused.message)
        else:
            login(request, user, backend="apps.directory.backends.EmployeeBackend")
            messages.success(
                request, f"Welcome, {user.employee.first_name}! Your account is ready."
            )
            return redirect("home")
    return render(request, "registration/signup.html", {"form": form})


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
