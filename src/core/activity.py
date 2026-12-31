# ---------------------------------------------------------------------------
# The activity log: one readable event per meaningful action, called from a view once it succeeds.
# A row stores a MESSAGES key and its parameters, never a sentence: each viewer reads it in their language.
# Labels in the parameters are stored in English, the gettext source, and translated when shown.
# Entity labels are stored, so an event still reads after its entity is soft-deleted.
# ---------------------------------------------------------------------------
import datetime

from django.utils import translation
from django.utils.html import conditional_escape, format_html
from django.utils.safestring import mark_safe
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .middleware import get_current_user


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def entity_label(obj):
    return getattr(obj, "display_name", None) or str(obj)


def log_activity(entity, verb, message, *, target=None, actor=None, **params):
    from .models import ActivityLog

    if actor is None:
        user = get_current_user()
        actor = user if (user is not None and getattr(user, "is_authenticated", False)) else None
    return ActivityLog.objects.create(
        actor=actor,
        verb=verb,
        entity_type=entity._meta.model_name,
        entity_id=entity.pk,
        entity_label=entity_label(entity),
        message=message,
        params=params,
        target_type=(target._meta.model_name if target is not None else ""),
        target_id=(target.pk if target is not None else None),
        target_label=(entity_label(target) if target is not None else ""),
    )


# With no language active, every gettext inside returns its English source.
def source(fn, *args):
    with translation.override(None):
        return fn(*args)


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

# A form label is its model field's verbose name with a capital, so the lowercase source is tried too.
def label(text):
    out = _(text)
    if out == text and text[:1].isupper():
        low = text[0].lower() + text[1:]
        found = _(low)
        if found != low:
            out = capfirst(found)
    return out


def _lower(text):
    return text[:1].lower() + text[1:]


def _qty(value):
    from .templatetags.formatting import qty

    return qty(value)


def _day(value):
    from .templatetags.formatting import day

    return day(datetime.date.fromisoformat(value))


def _edited(p):
    sentences = []
    if p.get("state"):
        sentences.append(_("Status changed to %(state)s.") % {"state": label(p["state"])})
    if p.get("fields"):
        sentences.append(_("Changed %(fields)s.") % {
            "fields": ", ".join(capfirst(label(f)) for f in p["fields"])})
    for what, on in p.get("flags", ()):
        sentences.append((_("Marked as %(what)s.") if on else _("No longer %(what)s."))
                         % {"what": _lower(label(what))})
    return " ".join(sentences) or _("Edited.")


def _amount(p, *keys):
    return {**p, **{k: _qty(p[k]) for k in keys}}


# One sentence, logged alike on what moved and on both places.
def _assigned(p):
    if p.get("from"):
        text = (_("%(name)s was assigned to %(to)s from %(from)s, due %(day)s.") if p.get("day")
                else _("%(name)s was assigned to %(to)s from %(from)s."))
    else:
        text = (_("%(name)s was assigned to %(to)s, due %(day)s.") if p.get("day")
                else _("%(name)s was assigned to %(to)s."))
    return text % {**p, "day": _day(p["day"]) if p.get("day") else ""}


# Logged alike on the new row and its place.
def _created_at(p):
    if p.get("kind") == "assembly":
        text = (_("An assembly %(name)s was created and assigned to %(to)s, due %(day)s.") if p.get("day")
                else _("An assembly %(name)s was created and assigned to %(to)s."))
    else:
        text = (_("An item %(name)s was created and assigned to %(to)s, due %(day)s.") if p.get("day")
                else _("An item %(name)s was created and assigned to %(to)s."))
    return text % {**p, "day": _day(p["day"]) if p.get("day") else ""}


MESSAGES = {
    "created": lambda p: _("Created."),
    "deleted": lambda p: _("Deleted."),
    "restored": lambda p: _("Restored."),
    "edited": _edited,

    "gallery_added": lambda p: (_("Added %(name)s to the gallery.") if p["count"] == 1 else ngettext(
        "Added %(count)d image to the gallery.", "Added %(count)d images to the gallery.", p["count"])) % p,
    "gallery_removed": lambda p: (_("Removed %(name)s from the gallery.") if p["count"] == 1 else ngettext(
        "Removed %(count)d image from the gallery.", "Removed %(count)d images from the gallery.",
        p["count"])) % p,
    "files_attached": lambda p: (_("Attached %(name)s.") if p["count"] == 1 else ngettext(
        "Attached %(count)d file.", "Attached %(count)d files.", p["count"])) % p,
    "files_removed": lambda p: (_("Removed %(name)s.") if p["count"] == 1 else ngettext(
        "Removed %(count)d file.", "Removed %(count)d files.", p["count"])) % p,

    "created_for": lambda p: _("Created for %(a)s.") % p,
    "component_added": lambda p: _("Added %(m)s as a component.") % p,
    "component_removed": lambda p: _("Removed component %(m)s.") % p,
    "added_to": lambda p: _("Added to %(a)s.") % p,
    "removed_from": lambda p: _("Removed from %(a)s.") % p,
    "returned_default": lambda p: _("Returned to the default location."),
    "returned_to": lambda p: _("Returned to %(loc)s.") % {"loc": p["loc"] or _("Unassigned")},
    "committed_copy": lambda p: _("Committed %(q)s to %(a)s (assembly copy).") % _amount(p, "q"),
    "committed": lambda p: _("Committed %(n)s %(unit)s to %(a)s.") % _amount(p, "n"),
    "committed_new": lambda p: _("Added %(n)s %(unit)s of new stock, committed to %(a)s.") % _amount(p, "n"),
    "stock_in": lambda p: _("Added %(n)s %(unit)s of %(m)s.") % _amount(p, "n"),
    "stock_out": lambda p: _("Removed %(n)s %(unit)s of %(m)s.") % _amount(p, "n"),
    "stock_returned": lambda p: _("Returned %(n)s %(unit)s from %(a)s.") % _amount(p, "n"),
    "on_hand_added": lambda p: _("Added %(n)s %(unit)s to on-hand.") % _amount(p, "n"),
    "on_hand_removed": lambda p: _("Removed %(n)s %(unit)s from on-hand.") % _amount(p, "n"),

    "assigned": _assigned,

    "asks_for_added": lambda p: _("Added %(n)s to the items it asks for.") % p,
    "asks_for_removed": lambda p: _("Removed %(n)s from the items it asks for.") % p,

    # Nothing logs this any more; it stays so History can still read the entries already written.
    "supplier_picked": lambda p: _("Sourcing %(item)s from %(sup)s.") % p,

    "from_invoice": lambda p: _("Created from invoice %(inv)s.") % p,
    "from_invoice_qty": lambda p: _("Created from invoice %(inv)s with %(qty)s %(unit)s.") % _amount(p, "qty"),
    "received": lambda p: _("Received %(qty)s %(unit)s from invoice %(inv)s. The lot now holds "
                            "%(total)s %(unit)s.") % _amount(p, "qty", "total"),
    "linked_qty": lambda p: _("Linked %(qty)s %(unit)s to invoice %(inv)s.") % _amount(p, "qty"),
    "linked": lambda p: _("Linked to invoice %(inv)s.") % p,
    "sold": lambda p: _("Sold on invoice %(inv)s.") % p,
    "sold_qty": lambda p: _("Sold %(qty)s %(unit)s on invoice %(inv)s.") % _amount(p, "qty"),
    "line_added": lambda p: _("Added the item %(what)s.") % p,
    "line_topped": lambda p: _("Added %(qty)s more of %(what)s, which now reads %(total)s.")
    % _amount(p, "qty", "total"),
    "line_changed": lambda p: _("Changed %(fields)s on %(what)s.") % {
        "fields": ", ".join(capfirst(label(f)) for f in p["fields"]), "what": p["what"]},
    "line_removed": lambda p: _("Removed the item %(what)s.") % p,
    "stock_created": lambda p: _("Created the stock for %(what)s.") % p,

    "unit_created": lambda p: _("%(name)s was created.") % p,
    "unit_edited": lambda p: _("%(name)s was edited.") % p,
    "unit_deleted": lambda p: _("%(name)s was deleted.") % p,
    "unit_restored": lambda p: _("%(name)s was restored.") % p,
    "unit_moved_away": lambda p: _("%(name)s was moved to %(place)s.") % p,
    "unit_moved_here": lambda p: _("%(name)s was moved here from %(place)s.") % p,
    "created_at": _created_at,

    "signed_in": lambda p: _("Signed in."),
    "signed_out": lambda p: _("Signed out."),
    "signed_in_qr": lambda p: _("Signed in by QR."),
    "password_set": lambda p: _("Set a password with a link."),
    "password_changed": lambda p: _("Changed the password."),
    "password_link": lambda p: _("Created a set up password link."),
    "forgot_asked": lambda p: _("Asked for a new password by email."),
    "forgot_paused": lambda p: ngettext(
        "Forgot password paused after %(n)d email within an hour.",
        "Forgot password paused after %(n)d emails within an hour.", p["n"]) % p,
    "locked_out": lambda p: ngettext(
        "Locked out after %(n)d failed sign-in from %(ip)s.",
        "Locked out after %(n)d failed sign-ins from %(ip)s.", p["n"]) % p,
    "locked_out_many": lambda p: ngettext(
        "Locked out after %(n)d failed sign-in from several addresses.",
        "Locked out after %(n)d failed sign-ins from several addresses.", p["n"]) % p,
    "unlocked": lambda p: _("Unlocked sign-in."),
    "two_factor_on": lambda p: _("Turned on two-factor authentication."),
    "two_factor_off": lambda p: _("Turned off two-factor authentication."),
    "two_factor_reset": lambda p: _("Reset two-factor authentication."),

    "api_token_created": lambda p: _("Created the API token %(name)s.") % p,
    "api_token_edited": lambda p: _("Edited the API token %(name)s.") % p,
    "api_token_enabled": lambda p: _("Enabled the API token %(name)s.") % p,
    "api_token_disabled": lambda p: _("Disabled the API token %(name)s.") % p,
    "api_token_deleted": lambda p: _("Deleted the API token %(name)s.") % p,

    "backup_taken": lambda p: _("Created the backup %(name)s.") % p,
    "backup_uploaded": lambda p: _("Uploaded the backup %(name)s.") % p,
    "backup_downloaded": lambda p: _("Downloaded the backup %(name)s.") % p,
    "backup_restored": lambda p: _("Restored the database from %(name)s.") % p,
    "backup_reencrypted": lambda p: _("Re-encrypted the backup %(name)s with the current key.") % p,
    "backup_deleted": lambda p: _("Deleted the backup %(name)s.") % p,
}


# An unknown key shows itself rather than failing the page. A linked name rides a token the escaping leaves alone.
def render_activity(row, links=None):
    fn = MESSAGES.get(row.message)
    if fn is None:
        return row.message
    params, anchors = dict(row.params or {}), {}
    for i, (key, url) in enumerate((links or {}).items()):
        if url and isinstance(params.get(key), str) and params[key]:
            token = "\x00%d\x00" % i
            anchors[token] = format_html('<a class="ref-link" href="{}">{}</a>', url, params[key])
            params[key] = token
    try:
        text = fn(params)
    except (KeyError, TypeError, ValueError):
        return row.message
    if not anchors:
        return text
    text = str(conditional_escape(text))
    for token, anchor in anchors.items():
        text = text.replace(token, anchor)
    return mark_safe(text)
