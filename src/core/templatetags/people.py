# ---------------------------------------------------------------------------
# A person shown in a table: a link to their user page for an admin, the plain email for anyone else.
# ---------------------------------------------------------------------------
from django import template
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils.html import format_html

from core.middleware import get_current_user, request_cache

register = template.Library()


# Live accounts only, keyed by lower-case email: a deleted account's page would 404.
def _live_users():
    cache = request_cache()
    if cache is not None and "live_users" in cache:
        return cache["live_users"]
    found = {email.lower(): pk for pk, email in get_user_model().objects.values_list("pk", "email")}
    if cache is not None:
        cache["live_users"] = found
    return found


# Security: admins only, as the user pages are; everyone else gets the email as text.
@register.simple_tag
def user_link(who):
    if not who:
        return ""
    is_user = hasattr(who, "_meta")
    email = who.email if is_user else str(who)
    viewer = get_current_user()
    pk = None
    if viewer is not None and getattr(viewer, "is_superuser", False):
        if is_user:
            pk = who.pk
        else:
            pk = _live_users().get(email.lower())
    if pk is None:
        return email
    return format_html('<a class="ref-link" href="{}" data-no-row>{}</a>',
                       reverse("inventory:user_preview", args=[pk]), email)
