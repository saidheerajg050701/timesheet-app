from django.conf import settings
from django.contrib import messages
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.urls import reverse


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
        return request.path in (reverse("profile"), reverse("logout")) or request.path.startswith(
            settings.STATIC_URL
        )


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
