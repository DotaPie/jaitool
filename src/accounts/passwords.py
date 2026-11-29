# ---------------------------------------------------------------------------
# Set up password links: the one way an account gets a password, apart from the setup wizard's admin.
# A new account has no password, so it cannot sign in until a link is used.
# The link is Django's reset token, never stored: a new password or a sign-in ends every older link.
# ---------------------------------------------------------------------------
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.db.models import Count
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.utils.translation import gettext as _

from core import mail

from .models import ForgotRequest

CREATED, FORGOT = "created", "forgot"


def link(user):
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return mail.absolute(reverse("password_set", args=[uid, token]))


# In the account's own language, never the language of whoever asked for the link.
def send(user, reason):
    created = reason == CREATED
    with translation.override(user.language):
        subject = _("Your JAI Tool account") if created else _("Set a new JAI Tool password")
        mail.send(user.email, subject, "set_password", {
            "reason": reason, "link": link(user), "name": user.first_name,
            "minutes": settings.PASSWORD_RESET_TIMEOUT // 60,
            "why": (_("an account was created for you.") if created else
                    _("a new password was requested for this account.")),
        })


def _window():
    return timezone.now() - settings.FORGOT_WINDOW


# Security: counted before the address typed is looked up, so the answer and its timing say nothing about it.
def note_forgot(ip):
    ForgotRequest.objects.filter(created_at__lt=_window()).delete()
    if ForgotRequest.objects.filter(ip_address=ip, created_at__gte=_window()).count() >= settings.FORGOT_ADDRESS_LIMIT:
        return None
    return ForgotRequest.objects.create(ip_address=ip).pk


# The accounts take_forgot refuses until their oldest email in the window ages out.
def paused():
    return set(ForgotRequest.objects.filter(user__isnull=False, created_at__gte=_window())
               .values("user").annotate(n=Count("pk")).filter(n__gte=settings.FORGOT_ACCOUNT_LIMIT)
               .values_list("user", flat=True))


# The account's row locked, so two racing requests cannot both take its last email. Returns the count sent, 0 if none.
def take_forgot(user, asked):
    with transaction.atomic():
        get_user_model().objects.select_for_update().filter(pk=user.pk).first()
        sent = ForgotRequest.objects.filter(user=user, created_at__gte=_window()).count()
        if sent >= settings.FORGOT_ACCOUNT_LIMIT:
            return 0
        ForgotRequest.objects.filter(pk=asked).update(user=user)
        return sent + 1
