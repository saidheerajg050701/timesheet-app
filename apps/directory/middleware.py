from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_cache_control

from apps.directory.services import sessions


class SessionTimeoutMiddleware:
    """Ends a login that was idle too long or lasted too long (services/sessions.py, D-200).
    The person is then not logged in: the page they asked for sends them to the login page like
    any other time, which says why."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/" + settings.STATIC_URL.lstrip("/")):
            return self.get_response(request)
        reason = ""
        if request.user.is_authenticated:
            now = timezone.now()
            reason = sessions.left(request.session, now).ended
            if reason:
                logout(request)
            elif not self.quiet(request):
                sessions.active(request.session, now)
        response = self.get_response(request)
        if reason:
            response.set_cookie(
                sessions.ENDED_COOKIE,
                reason,
                max_age=sessions.ENDED_AGE,
                httponly=True,
                samesite="Lax",
            )
        return response

    @staticmethod
    def quiet(request):
        """Requests a page makes by itself — asking how long is left, saving before the login
        ends — don't keep the login alive."""
        asking = request.method == "GET" and request.path == reverse("session")
        return asking or sessions.QUIET_HEADER in request.headers


class PasswordChangeRequiredMiddleware:
    """After an HR password reset, every page leads to Profile until a new one is chosen (D-91)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated and user.must_change_password and not self.allowed(request):
            messages.warning(request, "Choose a new password before you continue.")
            return redirect("profile")
        return self.get_response(request)

    @staticmethod
    def allowed(request):
        pages = (reverse("profile"), reverse("logout"), reverse("session"))
        return request.path in pages or request.path.startswith(settings.STATIC_URL)


class NoStoreMiddleware:
    """Every answer to a logged-in person says "do not store" (Cache-Control: no-store), pages
    and downloads alike (Refactor R4c, D-192).

    Without it a browser may keep a copy of a page and show it again on Back after the login
    has ended on the server, without asking the server — timesheets, registers, Project budget
    with its rates. The Django Admin already said so by itself. Static files (CSS, JavaScript,
    the font) hold nothing private and keep their own caching (D-131)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.path.startswith("/" + settings.STATIC_URL.lstrip("/")):
            return response
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            patch_cache_control(response, no_store=True)
        return response


class NoNulCharactersMiddleware:
    """A request whose address or form holds a NUL character (\\x00) is refused with 400.

    No keyboard types it and no browser sends it by accident. PostgreSQL can't store it in
    text, and a search or a save that carried one would crash there, where SQLite kept it
    (D-188). Refusing it here keeps both databases the same."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        for data in (request.GET, request.POST):
            for key, values in data.lists():
                if "\x00" in key or any("\x00" in value for value in values):
                    return HttpResponseBadRequest("This request can't be read.")
        return self.get_response(request)
