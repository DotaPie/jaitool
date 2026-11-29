# ---------------------------------------------------------------------------
# Two-factor sign-in: six-digit codes (TOTP) from any authenticator app, asked for after the password.
# Security: after the password the session holds only a pending marker; login() runs once the code passes.
# ---------------------------------------------------------------------------
import hmac
import time

import pyotp
from axes.handlers.proxy import AxesProxyHandler
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_login_failed
from django.utils import timezone
from django.utils.safestring import mark_safe

from core import crypto
from core.models import SystemSettings
from inventory import labels

ISSUER = "JAI Tool"

_PENDING = "two_factor_pending"
_CANDIDATE = "two_factor_candidate"


def mode():
    return SystemSettings.load().two_factor


def needed(user):
    current = mode()
    return current == SystemSettings.TwoFactor.REQUIRED or (
        current == SystemSettings.TwoFactor.OPTIONAL and bool(user.two_factor_secret))


# ---------------------------------------------------------------------------
# Pending sign-in
# ---------------------------------------------------------------------------

# Security: a new session key too, so a session id planted before the password cannot ride along.
def hold(request, user, remember, next_url):
    request.session.cycle_key()
    request.session[_PENDING] = {"user": user.pk, "remember": remember, "next": next_url, "at": time.time()}


def pending(request):
    held = request.session.get(_PENDING) or {}
    if time.time() - held.get("at", 0) > settings.TWO_FACTOR_WINDOW.total_seconds():
        return None, held
    return get_user_model().objects.filter(pk=held.get("user"), is_active=True).first(), held


def drop(request):
    request.session.pop(_PENDING, None)


# ---------------------------------------------------------------------------
# Codes
# ---------------------------------------------------------------------------

# Security: bound to the account, or a shared browser would hand one person's key to the next.
def candidate(request, user):
    held = request.session.get(_CANDIDATE) or {}
    secret = crypto.unseal(held.get("secret", "")) if held.get("user") == user.pk else ""
    if not secret:
        secret = pyotp.random_base32()
        request.session[_CANDIDATE] = {"user": user.pk, "secret": crypto.seal(secret)}
    return secret


# The code's time step when it is the previous, current or next code (clock drift), else None.
def step_of(secret, code):
    code = "".join((code or "").split())
    if not (secret and len(code) == 6 and code.isdigit()):
        return None
    totp = pyotp.TOTP(secret)
    now = totp.timecode(timezone.now())
    return next((s for s in (now - 1, now, now + 1) if hmac.compare_digest(totp.generate_otp(s), code)), None)


# Security: one conditional UPDATE, so a code works once even when two requests race with it.
def verify(user, code):
    step = step_of(user.two_factor_secret, code)
    return step is not None and get_user_model().objects.filter(
        pk=user.pk, two_factor_step__lt=step).update(two_factor_step=step) == 1


def enrol(request, user, secret, step):
    user.two_factor_secret = secret
    user.two_factor_step = step
    user.save(update_fields=["two_factor_secret", "two_factor_step", "updated_at"])
    request.session.pop(_CANDIDATE, None)


def clear(user):
    user.two_factor_secret = ""
    user.two_factor_step = 0
    user.save(update_fields=["two_factor_secret", "two_factor_step", "updated_at"])


# Security: sessions end too, as a reset may follow a stolen phone.
def reset(user):
    clear(user)
    user.end_sessions()


def qr(user, secret):
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=ISSUER)
    return mark_safe(labels.svg(labels.spec_from({"show": "qr", "margin": 0}), "", uri))


# ---------------------------------------------------------------------------
# Lockout
# ---------------------------------------------------------------------------

def locked(request, user):
    return not AxesProxyHandler.is_allowed(request, {"username": user.email})


# Sent as a failed sign-in, so wrong codes and wrong passwords count toward one lockout.
def failed(request, user):
    user_login_failed.send(sender=__name__, credentials={"username": user.email}, request=request)
    return getattr(request, "axes_locked_out", False)
