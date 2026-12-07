# ---------------------------------------------------------------------------
# The summary email: each subscriber's Attention tab, mailed by core.scheduler on its schedule.
# The cards are the Overview's own, so the email says what the tab says, under the same permissions.
# A subscriber whose tab is empty, or holds only events they muted, gets no email at all.
# ---------------------------------------------------------------------------
import logging
import smtplib
import time

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import translation
from django.utils.functional import SimpleLazyObject
from django.utils.translation import gettext as _

from core import alerts, mail, schedule, updates
from core.models import SystemSettings

from . import views
from .models import Assembly

logger = logging.getLogger(__name__)

# Seconds between two digests: providers cap messages per second (Resend: 2).
PACE = 0.6

# A tone's ink and its 15% tint on white, as app.css mixes them; mail clients have no color-mix.
TONES = {alerts.HIGH: ("#dc4a3f", "#fae4e2"), alerts.LOW: ("#e09a0b", "#faf0da")}


def cards(user, shared=None):
    shared = {} if shared is None else shared
    builds, backup = {}, None
    if user.can_view("assemblies"):
        if "builds" not in shared:
            shared["builds"] = views._assembly_states(Assembly.objects.all())
        builds = shared["builds"]
    if user.is_superuser:
        if "backup" not in shared:
            shared["backup"] = views._backup_state()
        backup = shared["backup"]
    if "stock" not in shared:
        shared["stock"] = SimpleLazyObject(views._build_stock)
    attention, _ongoing = views._overview_cards(user, builds, backup, shared["stock"])
    return [c for c in attention if not c.get("pending")]


def events(user):
    level = alerts.levels(SystemSettings.load())
    makers = views._overview_makers({}, None, {})
    counts = {c["key"]: c["count"] for c in cards(user)}
    rows = []
    for key, label, _default in alerts.EVENTS:
        area = makers[key][0]
        if level[key] not in (alerts.LOW, alerts.HIGH):
            continue
        if not (user.is_superuser if area is None else user.can_view(area)):
            continue
        rows.append({"key": key, "label": label, "group": alerts.GROUP_OF[key], "tone": level[key],
                     "count": counts.get(key, 0)})
    return rows


# In each subscriber's own language; the shared states hold translated words, so they are kept per language.
def message(cfg, user, shared=None):
    with translation.override(user.language):
        muted = set(user.digest_muted or [])
        per_language = None if shared is None else shared.setdefault(user.language, {})
        shown = [c for c in cards(user, per_language) if c["key"] not in muted]
        if not shown:
            return None
        for c in shown:
            c["url"] = c["link"] if c["external"] or not c["link"] else mail.absolute(c["link"])
            c["ink"], c["tint"] = TONES[c["tone"]]
        subject = _("JAI Tool: Attention (%(n)d)") % {"n": sum(c["count"] for c in shown)}
        return mail.message(cfg, user.email, subject, "digest", {
            "cards": shown, "name": user.first_name,
            "overview": mail.absolute(reverse("home")),
            "settings": mail.absolute(reverse("profile") + "?tab=email"),
            "why": _("Summary is on in your User settings."),
        })


def subscribers():
    return get_user_model().objects.filter(is_active=True, email_digest=True)


# Opening the connection can raise; a message the server refuses is logged, skipped and returned.
def send(cfg, users):
    if any(u.is_superuser for u in users):
        # Update available reads the cache only, and this process may never have asked GitHub.
        updates.latest()
    shared = {}
    pending = [m for m in (message(cfg, u, shared) for u in users) if m is not None]
    sent, failed = 0, []
    if not pending:
        return sent, failed
    with mail.connection(cfg) as conn:
        for i, msg in enumerate(pending):
            if i:
                time.sleep(PACE)
            try:
                conn.send_messages([msg])
            except (smtplib.SMTPException, OSError) as exc:
                failed.append((msg.to[0], mail.sentence(exc)))
                logger.warning("digest to %s not sent: %s", *failed[-1])
                continue
            sent += 1
    return sent, failed


def run_due():
    cfg = SystemSettings.load()
    if not cfg.email_enabled or not schedule.is_due(cfg, "summary", cfg.summary_last_run):
        return None

    # Claimed BEFORE sending, as an UPDATE (no history row), so a failed run never sends a second copy.
    SystemSettings.objects.filter(pk=1).update(summary_last_run=schedule.today(cfg))
    try:
        return send(cfg, list(subscribers().order_by("pk")))[0]
    except (smtplib.SMTPException, OSError) as exc:
        logger.warning("digests not sent: %s", mail.sentence(exc))
        return 0
