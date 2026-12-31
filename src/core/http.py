# ---------------------------------------------------------------------------
# Small HTTP helpers shared across apps.
# ---------------------------------------------------------------------------
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme


# Security: a target taken from the request may only lead back into this site, or it is an open redirect.
def same_origin(request, url):
    if url and url_has_allowed_host_and_scheme(
            url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return ""


def referer(request):
    return same_origin(request, request.META.get("HTTP_REFERER", ""))


def is_api(request):
    return request.path_info.startswith("/api/")


# The one shape of every refusal the API answers: errors is a list of (field or None, message).
def api_errors(errors, status):
    return JsonResponse({"errors": [{"field": field, "message": str(message)} for field, message in errors]},
                        status=status, json_dumps_params={"ensure_ascii": False})


# A caller passing a path must have validated it (same_origin); this helper cannot.
def hx_redirect(request, to, **kwargs):
    url = to if to.startswith("/") else reverse(to, kwargs=kwargs)
    if getattr(request, "htmx", False):
        resp = HttpResponse(status=204)
        resp["HX-Redirect"] = url
        return resp
    return redirect(url)
