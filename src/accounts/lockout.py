# ---------------------------------------------------------------------------
# The sign-in lockout (django-axes, configured in config.settings), as the rest of the app needs it.
# ---------------------------------------------------------------------------
import ipaddress
import math

from axes.handlers.database import AxesDatabaseHandler
from axes.models import AccessAttempt
from axes.signals import user_locked_out
from axes.utils import reset
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Max, Sum
from django.db.models.functions import Lower
from django.dispatch import receiver
from django.utils import timezone

from core.activity import log_activity
from core.models import ActivityLog


def _from_proxy(addr):
    try:
        ip = ipaddress.ip_address(addr or "")
    except ValueError:
        return False
    return any(ip in net for net in settings.TRUSTED_PROXY)


# Security: X-Forwarded-For only from a TRUSTED_PROXY, and only its LAST entry: every earlier one is the client's say.
def client_ip(request):
    remote = request.META.get("REMOTE_ADDR")
    if _from_proxy(remote):
        last = request.META.get("HTTP_X_FORWARDED_FOR", "").rsplit(",", 1)[-1].strip()
        try:
            return str(ipaddress.ip_address(last))
        except ValueError:
            pass
    return remote


# One number for both limits: the address's own count, or the account's shifted so its limit lands on axes' limit.
class LockoutHandler(AxesDatabaseHandler):
    def get_failures(self, request, credentials=None):
        here, account = (attempts.aggregate(n=Sum("failures_since_start"))["n"] or 0
                         for attempts in self.get_user_attempts(request, credentials))
        return max(here, account - (settings.ACCOUNT_FAILURE_LIMIT - settings.AXES_FAILURE_LIMIT))


# Counted as typed, every spelling of one address would get its own five tries: lowercased, they share them.
def username(request, credentials):
    raw = (credentials or {}).get(settings.AXES_USERNAME_FORM_FIELD)
    if raw is None:
        raw = getattr(request, "POST", {}).get(settings.AXES_USERNAME_FORM_FIELD)
    return (raw or "").strip().lower()


def _recent(**match):
    return AccessAttempt.objects.filter(
        attempt_time__gte=timezone.now() - settings.AXES_COOLOFF_TIME, **match)


# Summed the way LockoutHandler sums. A lock from any address counts, since unlock clears them all.
def _locks(**match):
    return [lock for by, limit in ((("username", "ip_address"), settings.AXES_FAILURE_LIMIT),
                                   (("username",), settings.ACCOUNT_FAILURE_LIMIT))
            for lock in _recent(**match).values(*by)
            .annotate(failures=Sum("failures_since_start"), last=Max("attempt_time"))
            .filter(failures__gte=limit)]


def _minutes(last, now):
    return max(1, math.ceil((last + settings.AXES_COOLOFF_TIME - now).total_seconds() / 60))


# Minutes left per locked account, keyed by its stored spelling so an exact email__in matches one saved with capitals.
def locked_out():
    now, last = timezone.now(), {}
    for r in _locks():
        if r["username"]:
            name = r["username"].lower()
            last[name] = max(last.get(name, r["last"]), r["last"])
    users = (get_user_model().objects.annotate(low=Lower("email")).filter(low__in=list(last))
             .values_list("email", "low"))
    return {email: _minutes(last[low], now) for email, low in users}


def minutes_left(email):
    last = max((r["last"] for r in _locks(username__iexact=email)), default=None)
    return 0 if last is None else _minutes(last, timezone.now())


def unlock(email):
    for name in set(AccessAttempt.objects.filter(username__iexact=email).values_list("username", flat=True)):
        reset(username=name)


# Once per lock: while locked, every further failure fires the signal again, one failure higher.
@receiver(user_locked_out)
def _log_lock(sender, request, username, ip_address, **kwargs):
    if getattr(request, "axes_failures_since_start", None) != settings.AXES_FAILURE_LIMIT:
        return
    user = get_user_model().objects.filter(email__iexact=username or "").first()
    if user is None:
        return
    here = _recent(username=username, ip_address=ip_address).aggregate(n=Sum("failures_since_start"))["n"] or 0
    if here >= settings.AXES_FAILURE_LIMIT:
        log_activity(user, ActivityLog.Verb.EDITED, "locked_out", n=settings.AXES_FAILURE_LIMIT, ip=ip_address)
    else:
        log_activity(user, ActivityLog.Verb.EDITED, "locked_out_many", n=settings.ACCOUNT_FAILURE_LIMIT)
