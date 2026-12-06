# ---------------------------------------------------------------------------
# Request-wide plumbing: the current user, a per-request cache, CSV export, the CSP and noindex headers,
# two safety nets.
# BaseModel.save reads the thread-local user to stamp created_by and updated_by.
# ---------------------------------------------------------------------------
import logging
import threading

from django.conf import settings
from django.core.exceptions import MiddlewareNotUsed
from django.db import connection
from django.db.utils import OperationalError

from . import export

logger = logging.getLogger(__name__)

_state = threading.local()


def get_current_user():
    return getattr(_state, "user", None)


def request_cache():
    return getattr(_state, "cache", None)


class CurrentUserMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        _state.user = getattr(request, "user", None)
        _state.cache = {}
        try:
            return self.get_response(request)
        finally:
            _state.user = None
            _state.cache = None


# Last in MIDDLEWARE, so the file still passes back through every other middleware's headers.
class CsvExportMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (export.requested(request) and response.status_code == 200 and not response.streaming
                and response.get("Content-Type", "").startswith("text/html")):
            return export.csv_response(request, response.content.decode(response.charset))
        return response


# HTML only: the policy governs what a page may run, and every other response here runs nothing.
class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if response.get("Content-Type", "").startswith("text/html"):
            response.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        return response


class NoIndexMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Robots-Tag", "noindex, nofollow")
        return response


# Logs once when https arrives but PUBLIC_URL says http: the cookies are then not marked secure.
class ProxySchemeMiddleware:
    def __init__(self, get_response):
        if settings.PUBLIC_URL.startswith("https://"):
            raise MiddlewareNotUsed
        self.get_response = get_response
        self.checked = False

    def __call__(self, request):
        if not self.checked:
            self.checked = True
            if request.is_secure():
                logger.error(
                    "The public address is %s but this request arrived over https, so the session and "
                    "CSRF cookies are NOT marked secure. Set PUBLIC_URL to the https address and "
                    "recreate the container (docker compose up -d web).", settings.PUBLIC_URL)
        return self.get_response(request)


# Asked up front: a dead database 500s inside the auth middleware before any exception reaches here.
class DatabaseDownMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            # Health check first: ensure_connection alone trusts a kept connection the server dropped.
            connection.close_if_health_check_failed()
            connection.ensure_connection()
        except OperationalError as exc:
            # Imported here: core.models imports this module, so a module-level import is a cycle.
            from .views import database_down

            return database_down(request, exc)
        return self.get_response(request)
