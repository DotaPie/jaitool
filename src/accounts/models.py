# ---------------------------------------------------------------------------
# The email-login User: profile, per-user preferences and the stored permission rungs.
# Unlike the inventory, a deleted account is gone for good; it is not a BaseModel and keeps no history.
# ---------------------------------------------------------------------------
import hashlib
import secrets

from django.conf import settings
from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import AbstractUser
from django.contrib.sessions.models import Session
from django.db import models
from django.db.models.functions import Upper
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core import crypto
from core.models import (CustomFieldsMixin, DefaultThumbnailMixin, ImageDerivativesMixin,
                         entity_image_upload_to)

from . import perms
from .managers import UserManager

SHORT_NAME_MAX = 13


# Base order matters: CustomFieldsMixin first, so search_text is rebuilt before the image derivatives.
class User(DefaultThumbnailMixin, CustomFieldsMixin, ImageDerivativesMixin, AbstractUser):
    username = None

    # Re-declared without AbstractUser's blank=True, so every form and full_clean require them.
    first_name = models.CharField(_("first name"), max_length=150)
    last_name = models.CharField(_("last name"), max_length=150)

    # Not unique=True: unique ignoring case, through the constraint in Meta.
    email = models.EmailField(_("email address"))
    image = models.ImageField(
        _("photo"), upload_to=entity_image_upload_to, blank=True, null=True)

    class Language(models.TextChoices):
        ENGLISH = "en", "English"
        SLOVAK = "sk", "Slovenčina"

    class Theme(models.TextChoices):
        PORCELAIN = "porcelain", _("Porcelain (Light)")
        LINEN = "linen", _("Linen (Light)")
        GRAPHITE = "graphite", _("Graphite (Light)")
        SAKURA = "sakura", _("Sakura (Light)")
        PAPER = "paper", _("Paper (Light)")
        NAVY_RAIL = "navy_rail", _("Navy rail (Light)")
        MIDNIGHT = "midnight", _("Midnight (Dark)")
        CARBON = "carbon", _("Carbon (Dark)")
        FJORD = "fjord", _("Fjord (Dark)")
        SLATE = "slate", _("Slate (Dark)")
        INK = "ink", _("Ink (Dark)")
        DUSK = "dusk", _("Dusk (Dark)")
        STEEL = "steel", _("Steel (Dark)")

    class Corners(models.TextChoices):
        SQUARE = "square", _("Square")
        SHARP = "sharp", _("Sharp")
        CRISP = "crisp", _("Crisp")
        MEDIUM = "medium", _("Medium")
        SOFT = "soft", _("Soft")
        ROUND = "round", _("Round")

    class OpenRowsIn(models.TextChoices):
        OVERVIEW = "overview", _("Overview")
        EDIT = "edit", _("Edit")

    class ExportToCsv(models.TextChoices):
        SHOWN = "shown", _("Shown columns")
        ALL = "all", _("All columns")

    class RowHeight(models.TextChoices):
        COMPACT = "compact", _("Compact")
        COMFORTABLE = "comfortable", _("Comfortable")

    class CompactSidebar(models.TextChoices):
        OFF = "off", _("Off")
        AUTO = "auto", _("Auto")
        ALWAYS = "always", _("Always")

    preferred_language = models.CharField(
        _("language"), max_length=5, choices=Language.choices, default=Language.ENGLISH
    )
    theme = models.CharField(
        _("theme"), max_length=20, choices=Theme.choices, default=Theme.PORCELAIN
    )
    corners = models.CharField(
        _("corners"), max_length=10, choices=Corners.choices, default=Corners.ROUND
    )
    compact_sidebar = models.CharField(
        _("compact sidebar"), max_length=6, choices=CompactSidebar.choices, default=CompactSidebar.OFF
    )
    different_thumbnail_corners = models.BooleanField(
        _("different thumbnail corners"), default=False
    )
    thumbnail_corners = models.CharField(
        _("thumbnail corners"), max_length=10, choices=Corners.choices, default=Corners.ROUND
    )

    # Keyed by table, not by param. An absent entry is "never touched", an empty list is kept.
    table_prefs = models.JSONField(default=dict, blank=True, editable=False)
    label_prefs = models.JSONField(default=dict, blank=True, editable=False)
    sync_page_size = models.BooleanField(
        _("sync rows per page"), default=True
    )
    sync_columns = models.BooleanField(
        _("sync shown columns"), default=True
    )
    remember_filters = models.BooleanField(
        _("remember row filters"), default=False
    )
    pop_out_thumbnails = models.BooleanField(
        _("pop out thumbnails"), default=True
    )
    open_rows_in = models.CharField(
        _("open rows in"), max_length=8, choices=OpenRowsIn.choices, default=OpenRowsIn.EDIT
    )
    export_to_csv = models.CharField(
        _("export to CSV"), max_length=5, choices=ExportToCsv.choices, default=ExportToCsv.SHOWN
    )
    row_height = models.CharField(
        _("row height"), max_length=11, choices=RowHeight.choices, default=RowHeight.COMPACT
    )
    email_digest = models.BooleanField(_("summary"), default=False)

    # The muted events, never the wanted ones, so a new event reaches everybody without a migration.
    digest_muted = models.JSONField(default=list, blank=True, editable=False)

    perm_items = models.IntegerField(
        _("items"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_item_blueprints = models.IntegerField(
        _("items - blueprints"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_assemblies = models.IntegerField(
        _("assemblies"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_assembly_blueprints = models.IntegerField(
        _("assemblies - blueprints"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_invoices = models.IntegerField(
        _("invoices"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_maintenance = models.IntegerField(
        _("maintenance"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_categories = models.IntegerField(
        _("categories"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_partners = models.IntegerField(
        _("partners"), choices=perms.Level.choices, default=perms.Level.NONE)
    perm_locations = models.IntegerField(
        _("locations"), choices=perms.Level.choices, default=perms.Level.NONE)

    # Empty until enrolled. The step is the last accepted code's time step: a code works once.
    two_factor_secret = crypto.SealedField(blank=True, editable=False)
    two_factor_step = models.PositiveIntegerField(default=0, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # No HistoricalRecords: every snapshot names the photo, so cleanup could never collect a replaced one.
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    # As BaseModel's: what a CSV cell names a user by.
    NAME_FIELD = "email"

    # Spelled out: Django takes Meta from the first parent, and the verbose names would silently go.
    class Meta:
        verbose_name = _("user")
        verbose_name_plural = _("users")

        # On UPPER(email), not the field, which is why settings silences auth.W004.
        constraints = [
            models.UniqueConstraint(
                Upper("email"),
                name="unique_user_email",
                violation_error_message=_("Another account already uses that email address."),
            ),
        ]

    objects = UserManager()

    # Security: a session left behind would come back to life with the account. The table has no user column.
    def end_sessions(self):
        uid = str(self.pk)
        mine = [s.session_key for s in Session.objects.filter(expire_date__gt=timezone.now()).iterator()
                if s.get_decoded().get(SESSION_KEY) == uid]
        Session.objects.filter(session_key__in=mine).delete()

    # The email, since two colleagues can share a name. Deliberately no display_name.
    def __str__(self):
        return self.email

    @property
    def short_name(self):
        first, last = self.first_name.strip(), self.last_name.strip()
        if not (first or last):
            return self.email
        full = " ".join(p for p in (first, last) if p)
        if len(full) <= SHORT_NAME_MAX:
            return full
        if first and last:
            half = f"{first[0].upper()}. {last}"
            return half if len(half) <= SHORT_NAME_MAX else f"{first[0].upper()}. {last[0].upper()}."
        return f"{(first or last)[0].upper()}."

    # Only a language actually offered: anything else leaks Django's own bundled translations.
    @property
    def language(self):
        offered = dict(settings.LANGUAGES)
        return self.preferred_language if self.preferred_language in offered else settings.LANGUAGE_CODE

    @property
    def effective_thumbnail_corners(self):
        return self.thumbnail_corners if self.different_thumbnail_corners else self.corners

    @property
    def initials(self):
        parts = [p.strip() for p in (self.first_name, self.last_name) if p.strip()]
        return " ".join(f"{p[0].upper()}." for p in parts) or self.email

    @property
    def full_name(self):
        full = " ".join(p for p in (self.first_name.strip(), self.last_name.strip()) if p)
        return full or self.email

    # ---------------------------------------------------------------------------
    # Permission grid
    # ---------------------------------------------------------------------------

    @property
    def role_label(self):
        if not self.is_active:
            return _("Disabled")
        return _("Admin") if self.is_superuser else _("User")

    # Security: what the API token in use allows, set by ApiToken.user_for alone. An area it leaves out is not limited.
    token_permissions = {}

    def level(self, area):
        if not (self.is_authenticated and self.is_active):
            return perms.Level.NONE
        own = perms.Level.DELETE if self.is_superuser else getattr(self, perms.FIELD[area], perms.Level.NONE)
        return perms.Level(min(own, self.token_permissions.get(area, own)))

    def can_view(self, area):
        return self.level(area) >= perms.Level.VIEW

    def can_add(self, area):
        return self.level(area) >= perms.Level.EDIT

    def can_edit(self, area):
        return self.level(area) >= perms.Level.EDIT

    def can_delete(self, area):
        return self.level(area) >= perms.Level.DELETE

    @property
    def grid(self):
        return [(key, label, self.level(key)) for key, label in perms.AREAS]

    @property
    def access(self):
        return {
            area: {
                "level": self.level(area),
                "view": self.can_view(area),
                "view_why": "" if self.can_view(area) else perms.needs(perms.Level.VIEW, area),
                "add": self.can_add(area),
                "edit": self.can_edit(area),
                "delete": self.can_delete(area),
            }
            for area, _label in perms.AREAS
        }


# ---------------------------------------------------------------------------
# API tokens
# ---------------------------------------------------------------------------

# Security: only the digest is stored, and the token is 256 random bits, so a plain one is enough.
def _token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


# A program holding one acts as its user on /api/, with that user's own permissions or lower ones.
class ApiToken(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="api_tokens")
    name = models.CharField(_("name"), max_length=100)
    digest = models.CharField(max_length=64, unique=True, editable=False)
    enabled = models.BooleanField(_("enabled"), default=True)

    # The last day it works. Empty is never expiring.
    expires_on = models.DateField(_("expires on"), null=True, blank=True)

    # Area to rung. An area left out follows the user.
    permissions = models.JSONField(default=dict, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name", "id"]

    def __str__(self):
        return self.name

    # Returns the token itself, which is shown once and never again.
    def issue(self):
        token = "jt_" + secrets.token_urlsafe(32)
        self.digest = _token_digest(token)
        self.save()
        return token

    @property
    def expired(self):
        return self.expires_on is not None and self.expires_on < timezone.localdate()

    @classmethod
    def user_for(cls, token):
        row = (cls.objects.select_related("user")
               .filter(digest=_token_digest(token), enabled=True, user__is_active=True).first())
        if row is None or row.expired:
            return None
        row.user.token_permissions = row.permissions
        return row.user


# ---------------------------------------------------------------------------
# Forgot password
# ---------------------------------------------------------------------------

# One Forgot password request, kept for FORGOT_WINDOW: the per-address and per-account limits count these.
class ForgotRequest(models.Model):
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    # Set only once an email went out, so the account's limit counts what it was actually sent.
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
