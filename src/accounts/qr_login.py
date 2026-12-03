# ---------------------------------------------------------------------------
# Sign in by QR: a signed-in desktop hands its session to a phone through a short-lived link.
# The token is never stored: it carries the user, the page and last_login, and the sign-in moves last_login.
# The link uses PUBLIC_URL, as the request's host may be unreachable from a phone.
# ---------------------------------------------------------------------------
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.urls import reverse

# Longer than the popup's 10-second refresh in app.js, so the code on screen always still works.
LIFETIME = 15

_SALT = "accounts.qr_login"


def _stamp(user):
    return user.last_login.isoformat() if user.last_login else ""


def link(user, path):
    token = signing.dumps([user.pk, path, _stamp(user)], salt=_SALT)
    return settings.PUBLIC_URL.rstrip("/") + reverse("phone_qr_login", args=[token])


def redeem(token):
    try:
        pk, path, stamp = signing.loads(token, salt=_SALT, max_age=LIFETIME)
    except (signing.BadSignature, ValueError):
        return None
    user = get_user_model().objects.filter(pk=pk, is_active=True).first()
    if user is None or _stamp(user) != stamp:
        return None
    return user, path
