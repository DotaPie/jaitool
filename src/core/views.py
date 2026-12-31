# ---------------------------------------------------------------------------
# The pages outside inventory: System settings, the media route, Backup & Restore, the error pages, health,
# robots.txt.
# ---------------------------------------------------------------------------
import logging
import os
import smtplib

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.sessions.models import Session
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.template.defaultfilters import filesizeformat
from django.utils.dates import WEEKDAYS_ABBR
from django.utils.http import content_disposition_header
from django.utils.text import capfirst
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from accounts import perms
from inventory import digest

from . import alerts, choices
from . import backups as store
from . import errors, mail, media, plurals, setup
from .forms import SCHEDULES, SystemSettingsForm
from .http import api_errors, hx_redirect, is_api
from .models import ActivityLog, SystemSettings
from .toasts import fail, ok

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# System settings
# ---------------------------------------------------------------------------

# Whitelisted: the value is written into the page's Alpine state.
SETTINGS_TABS = ("general", "security", "backups", "cleanup", "email", "alerts")
EMAIL_FIELDS = ("email_enabled", "smtp_host", "smtp_port", "smtp_security", "smtp_username",
                "smtp_password", "email_from")

# Posted as "to" by the Everyone switch, beside the Send to pick it overrides.
EVERYONE = "all"


def _asked_tab(value):
    return value if value in SETTINGS_TABS else "general"


def _mail_users():
    return get_user_model().objects.filter(is_active=True)


def schedule_context(form):
    days = [str(WEEKDAYS_ABBR[i]) for i in range(7)]
    schedules = {prefix: form.schedule_state(prefix) for prefix in SCHEDULES
                 if prefix + "_repeat" in form.fields}
    schedules["text"] = {
        "on": _("Every %(days)s at %(time)s"),
        "every": {
            "days": plurals.forms(lambda n: ngettext(
                "Every day at %(time)s", "Every %(n)s days at %(time)s", n)),
            "weeks": plurals.forms(lambda n: ngettext(
                "Every week at %(time)s", "Every %(n)s weeks at %(time)s", n)),
            "months": plurals.forms(lambda n: ngettext(
                "Every month at %(time)s", "Every %(n)s months at %(time)s", n)),
        },
        "days": days,
    }
    return {"schedules": schedules, "weekdays": list(enumerate(days))}


@login_required
@perms.require(admin=True)
def system_settings(request):
    # A row of its own, never the shared load(): a rejected POST writes onto its instance.
    settings_obj = SystemSettings.objects.get_or_create(pk=1)[0]
    form = SystemSettingsForm(request.POST or None, instance=settings_obj)
    if request.method == "POST" and form.is_valid():
        # Unsaved when nothing moved: a no-op must not write a history row.
        if form.has_changed():
            required = ("two_factor" in form.changed_data
                        and form.cleaned_data["two_factor"] == SystemSettings.TwoFactor.REQUIRED)
            form.save()

            # Security: a session that never gave a code would go on, and could sign a phone in by QR.
            if required:
                Session.objects.exclude(session_key=request.session.session_key).delete()
            ok(request, _("Settings saved"))
        else:
            ok(request, _("Nothing changed"))

        # The tab rides the query string, never a hidden input, which the dirty guard would read as an edit.
        return hx_redirect(
            request, f"{reverse('system_settings')}?tab={_asked_tab(request.GET.get('tab'))}")
    if request.method == "POST":
        fail(request, _("Check the form"))
    if any(name.startswith("qr_") or name == "two_factor" for name in form.errors):
        open_tab = "security"
    elif any(name.startswith("backup_") for name in form.errors):
        open_tab = "backups"
    elif any(name.startswith("cleanup_") for name in form.errors):
        open_tab = "cleanup"
    elif any(name.startswith("alert_") for name in form.errors):
        open_tab = "alerts"
    elif any(name in EMAIL_FIELDS or name.startswith("summary_") for name in form.errors):
        open_tab = "email"
    else:
        open_tab = _asked_tab(request.GET.get("tab"))

    summary_users = list(choices.ordered(digest.subscribers()))

    # Never Everyone by default: one click would mail every subscriber.
    summary_pick = next((u.pk for u in summary_users if u.pk == request.user.pk),
                        summary_users[0].pk if summary_users else None)

    # The section is spelled out: core must not import inventory._SECTIONS.
    return render(
        request,
        "system_settings.html",
        {"form": form, "open_tab": open_tab,
         **schedule_context(form),
         "alert_groups": [(_("%(group)s (admin only)") % {"group": group} if admin else group,
                           [form["alert_" + key] for key, _label, _default in events if "alert_" + key in form.fields])
                          for group, admin, events in alerts.GROUPS],
         "mail_users": choices.ordered(_mail_users()),
         "summary_users": summary_users, "summary_pick": summary_pick, "everyone": EVERYONE,
         "section": _("System settings"), "section_icon": "icons/lucide/settings.html"},
    )


# ---------------------------------------------------------------------------
# Test and summary emails
# ---------------------------------------------------------------------------

def _picked(request, users):
    pk = request.POST.get("to", "")
    return users.filter(pk=pk).first() if pk.isdigit() else None


def _mail_form(request):
    form = SystemSettingsForm(request.POST, instance=SystemSettings.objects.get_or_create(pk=1)[0])
    if form.is_valid():
        return form.instance

    # A send answers with a toast only, so the reason it stops must be in the toast.
    if any(n in form.errors and not str(form.data.get(n) or "").strip() for n in SystemSettingsForm.EMAIL_REQUIRED):
        fail(request, _("Email provider not configured"))
        return None
    name, errors = next(iter(form.errors.items()))
    field = form.fields.get(name)
    fail(request, _("%(field)s: %(error)s") % {"field": capfirst(field.label), "error": errors[0]}
         if field is not None else errors[0])
    return None


def _no_user(request):
    fail(request, _("User not found"))
    return render(request, "_toasts_oob.html")


# Sends over the typed values, not the saved ones, and saves nothing.
@login_required
@perms.require(admin=True)
@require_POST
def email_test(request):
    cfg = _mail_form(request)
    if cfg is None:
        return render(request, "_toasts_oob.html")
    user = _picked(request, _mail_users())
    if user is None:
        return _no_user(request)
    try:
        mail.send_test(user.email, user.first_name, cfg)
    except mail.MailError as exc:
        fail(request, _("Test email failed: %(why)s") % {"why": exc})
    else:
        ok(request, _("Test email sent to %(to)s") % {"to": user.email})
    return render(request, "_toasts_oob.html")


# The real summary over the typed values, outside the schedule: the next scheduled run still goes out.
@login_required
@perms.require(admin=True)
@require_POST
def email_summary(request):
    cfg = _mail_form(request)
    if cfg is None:
        return render(request, "_toasts_oob.html")
    if not cfg.email_enabled:
        fail(request, _("Email is off"))
        return render(request, "_toasts_oob.html")
    everyone = EVERYONE in request.POST.getlist("to")
    if everyone:
        users = list(digest.subscribers().order_by("pk"))
    else:
        user = _picked(request, digest.subscribers())
        if user is None:
            return _no_user(request)
        users = [user]
    try:
        sent, failed = digest.send(cfg, users)
    except (smtplib.SMTPException, OSError) as exc:
        fail(request, _("Summary failed: %(why)s") % {"why": mail.sentence(exc)})
        return render(request, "_toasts_oob.html")
    if failed:
        fail(request, _("Summary failed: %(why)s") % {"why": failed[0][1]})
    elif not sent:
        ok(request, _("Nothing to send"))
    elif everyone:
        ok(request, ngettext("Summary sent to %(n)d user", "Summary sent to %(n)d users", sent) % {"n": sent})
    else:
        ok(request, _("Summary sent to %(to)s") % {"to": users[0].email})
    return render(request, "_toasts_oob.html")


# ---------------------------------------------------------------------------
# Media
# ---------------------------------------------------------------------------

# The signature is the permission check: only a page that showed this user the picture issued it.
@login_required
def media_file(request, name):
    if not media.signed(request.user, name, request.GET.get("s", "")):
        raise Http404
    return media.serve_file(name, os.path.basename(name))


# ---------------------------------------------------------------------------
# Backup & restore
# ---------------------------------------------------------------------------

# Not log_activity: after a restore the thread's user row may be gone, and the insert would fail.
def _log(request, verb, message, name):
    user_model = get_user_model()
    actor = user_model.objects.filter(pk=request.user.pk).first()
    return ActivityLog.objects.create(
        actor=actor, actor_email=request.user.email, verb=verb,
        entity_type=SystemSettings._meta.model_name, entity_id=1,
        entity_label=str(SystemSettings.load()), message=message, params={"name": name},
    )


def _backup_or_404(name):
    row = store.find(name)
    if row is None:
        raise Http404
    return row


def _to_backups():
    return redirect("backups")


def _backup_bar(rows):
    use = store.usage(rows)
    facts = [(_("Backups on disk"), filesizeformat(use["on_disk"]))]
    if use["free"] is not None:
        facts.append((_("Free space"), filesizeformat(use["free"])))
    facts.append((_("File pooling saving"), filesizeformat(use["saved"])))
    return {"buttons": [], "facts": [{"label": label, "value": value} for label, value in facts]}


@login_required
@perms.require(admin=True)
def backup_list(request):
    rows = store.listing()
    return render(
        request,
        "backups.html",
        {
            "bar": _backup_bar(rows),
            "rows": rows,
            "needs_key": any(row.needs_key for row in rows),
            "suffix": store.SUFFIX,
            "ask_key": request.GET.get("key") == "1",
            "section": _("Backup & Restore"), "section_icon": "icons/lucide/archive.html",
        },
    )


@login_required
@perms.require(admin=True)
@require_POST
def backup_create(request):
    try:
        with store.lock() as got:
            if not got:
                fail(request, _("Another backup is running"))
                return _to_backups()
            made = store.create(source=store.MANUAL, actor=request.user)
    except (store.BackupError, OSError) as exc:
        fail(request, _("Backup failed: %(why)s") % {"why": exc})
        return _to_backups()
    _log(request, ActivityLog.Verb.CREATED, "backup_taken", made.name)
    ok(request, _("Backup created"))
    return _to_backups()


@login_required
@perms.require(admin=True)
@require_POST
@sensitive_post_parameters("key")
def backup_upload(request):
    upload = request.FILES.get("file")
    if upload is None:
        fail(request, _("Choose a %(suffix)s file") % {"suffix": store.SUFFIX})
        return hx_redirect(request, "backups")
    try:
        with store.lock() as got:
            if not got:
                fail(request, _("Another backup is running"))
                return hx_redirect(request, "backups")
            stored = store.store_upload(upload, actor=request.user, key=request.POST.get("key", ""))
    except store.KeyNeeded as exc:
        fail(request, _("Upload failed: %(why)s") % {"why": exc})
        return hx_redirect(request, reverse("backups") + "?key=1")
    except (store.BackupError, OSError) as exc:
        fail(request, _("Upload failed: %(why)s") % {"why": exc})
        return hx_redirect(request, "backups")
    _log(request, ActivityLog.Verb.CREATED, "backup_uploaded", stored.name)
    ok(request, _("Backup uploaded"))
    return hx_redirect(request, "backups")


@login_required
@perms.require(admin=True)
@sensitive_post_parameters("key")
def backup_download(request, name):
    row = _backup_or_404(name)
    try:
        chunks = store.download(row, key=request.POST.get("key", ""))
    except (store.BackupError, OSError) as exc:
        fail(request, _("Download failed: %(why)s") % {"why": exc})
        return _to_backups()
    _log(request, ActivityLog.Verb.DOWNLOADED, "backup_downloaded", row.name)
    response = StreamingHttpResponse(chunks, content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(True, row.name)
    return response


@login_required
@perms.require(admin=True)
@require_POST
@sensitive_post_parameters("key")
def backup_restore(request, name):
    row = _backup_or_404(name)
    try:
        with store.lock() as got:
            if not got:
                fail(request, _("Another backup is running"))
                return _to_backups()
            store.restore(row, actor=request.user, key=request.POST.get("key", ""))
    except (store.BackupError, OSError) as exc:
        fail(request, _("Restore failed: %(why)s") % {"why": exc})
        return _to_backups()
    _log(request, ActivityLog.Verb.RESTORED, "backup_restored", row.name)
    ok(request, _("Database restored"))
    return _to_backups()


def _reencrypt_body(request, **ctx):
    return render(request, "_backup_reencrypt_body.html", ctx)


@login_required
@perms.require(admin=True)
@require_POST
@sensitive_post_parameters("key")
def backup_key_check(request):
    row = store.find(request.POST.get("name", ""))
    key = request.POST.get("key", "")
    state = "" if row is None or not key.strip() else "valid" if store.key_opens(row, key) else "invalid"
    return render(request, "_backup_key_note.html", {"state": state})


@login_required
@perms.require(admin=True)
@require_POST
@sensitive_post_parameters("key")
def backup_reencrypt_check(request):
    key = request.POST.get("key", "")
    if not key.strip():
        return _reencrypt_body(request)
    opens, waiting = store.reencrypt_count(key)
    n = len(opens)
    tone = "is-ready" if n and n == waiting else "is-partial" if n else ""
    note = ngettext("Opens %(n)d/%(of)d backup", "Opens %(n)d/%(of)d backups", waiting) % {"n": n, "of": waiting}
    return _reencrypt_body(request, ready=bool(n), total=n, note=note, tone=tone)


# One backup per request, each answer firing the next: the bar moves, and a closed tab stops between two backups.
@login_required
@perms.require(admin=True)
@require_POST
@sensitive_post_parameters("key")
def backup_reencrypt(request):
    key = request.POST.get("key", "")
    try:
        total = max(1, int(request.POST.get("total", "")))
    except ValueError:
        total = 1
    if request.POST.get("start"):
        return _reencrypt_body(request, total=total, done=0, left=total, percent=0)
    try:
        with store.lock() as got:
            if not got:
                fail(request, _("Another backup is running"))
                return hx_redirect(request, "backups")
            name, left = store.reencrypt_next(key)
    except (store.BackupError, OSError) as exc:
        fail(request, _("Re-encrypting failed: %(why)s") % {"why": exc})
        return hx_redirect(request, "backups")
    if name is None:
        fail(request, _("That key opens no waiting backup"))
        return hx_redirect(request, "backups")
    _log(request, ActivityLog.Verb.EDITED, "backup_reencrypted", name)
    done = max(0, total - left)
    if not left:
        ok(request, ngettext("%(n)d backup re-encrypted", "%(n)d backups re-encrypted", done) % {"n": done})
        return hx_redirect(request, "backups")
    return _reencrypt_body(request, total=total, done=done, left=left, percent=min(100, done * 100 // total))


@login_required
@perms.require(admin=True)
@require_POST
def backup_delete(request, name):
    row = _backup_or_404(name)
    try:
        store.delete(row)

        # Busy, the pool waits for the next sweep: a file left there only costs space.
        with store.lock() as got:
            if got:
                store.sweep_pool()
    except OSError as exc:
        fail(request, _("Delete failed: %(why)s") % {"why": exc})
        return _to_backups()
    _log(request, ActivityLog.Verb.DELETED, "backup_deleted", row.name)
    ok(request, _("Backup deleted"))
    return _to_backups()


# ---------------------------------------------------------------------------
# Error pages
# ---------------------------------------------------------------------------

# No database and no login: an error page that queries can fail for the reason it is explaining.
def error_page(request, code, reason=None, joke=None):
    if is_api(request):
        return api_errors([(None, errors.phrase(code, reason))], code)
    return render(request, "error.html", {"code": code, "phrase": errors.phrase(code, reason),
                                          "error_joke": joke or errors.for_code(code)}, status=code)


def error_400(request, exception=None):
    return error_page(request, 400)


def error_403(request, exception=None):
    return error_page(request, 403)


def error_404(request, exception=None):
    return error_page(request, 404)


def error_500(request):
    return error_page(request, 500)


# Runs ahead of the session and auth middleware. The reason goes to the log, never the page.
def database_down(request, reason):
    logger.error("Database unreachable (%s): %s", setup.database_label(), " ".join(str(reason).split()))
    return error_page(request, 503, errors.DATABASE_DOWN_REASON, errors.DATABASE_DOWN)


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

# DatabaseDownMiddleware has already answered 503 when the database is down.
def health(request):
    return HttpResponse("ok", content_type="text/plain")


# ---------------------------------------------------------------------------
# Robots
# ---------------------------------------------------------------------------

def robots(request):
    return HttpResponse("User-agent: *\nDisallow: /\n", content_type="text/plain")
