# ---------------------------------------------------------------------------
# Middleware for the signed-in account, placed after AuthenticationMiddleware.
# SessionRefreshMiddleware saves a signed-in session once a day, and only a save restarts its expiry.
# SignInRedirectMiddleware sends the whole page to sign-in when an htmx request finds no session.
# ApiTokenMiddleware signs a program in on /api/ by the token it sends.
# UserLanguageMiddleware activates each user's saved UI language over LocaleMiddleware's pick, so it runs after that too.
# ---------------------------------------------------------------------------
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.http import HttpResponse
from django.shortcuts import resolve_url
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from core.http import api_errors, is_api
from core.models import SystemSettings

from .models import ApiToken

_REFRESHED = "refreshed"


# Not SESSION_SAVE_EVERY_REQUEST: a parallel request would save its stale copy over a fresh toast.
class SessionRefreshMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        today = timezone.now().date().isoformat()
        if SESSION_KEY in request.session and request.session.get(_REFRESHED) != today:
            request.session[_REFRESHED] = today
        return self.get_response(request)


# Security: a session never counts here, or a page of another site could use the API with the browser's cookie.
class ApiTokenMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not is_api(request):
            return self.get_response(request)
        if not SystemSettings.load().api_enabled:
            return api_errors([(None, _("The API is switched off in System settings."))], 403)
        scheme, _sep, token = request.headers.get("Authorization", "").partition(" ")
        user = ApiToken.user_for(token.strip()) if scheme.lower() == "bearer" else None
        if user is None:
            resp = api_errors([(None, _("Send a valid API token as Authorization: Bearer <token>."))], 401)
            resp["WWW-Authenticate"] = "Bearer"
            return resp
        request.user = user
        return self.get_response(request)


class SignInRedirectMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    # htmx follows a redirect itself, so it would swap the sign-in page into the region it asked for.
    def __call__(self, request):
        response = self.get_response(request)
        if response.status_code != 302 or not request.headers.get("HX-Request"):
            return response
        sign_in = urlsplit(response["Location"]).path
        if sign_in not in (resolve_url(settings.LOGIN_URL), reverse("phone_login")):
            return response

        # Back to the page, never the fragment's own URL; LoginView vets the host of next itself.
        page = urlsplit(request.headers.get("HX-Current-URL", ""))
        back = page.path + ("?" + page.query if page.query else "")
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = sign_in + ("?" + urlencode({"next": back}) if page.path else "")
        return resp


class UserLanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            translation.activate(user.language)
            request.LANGUAGE_CODE = user.language
        return self.get_response(request)
