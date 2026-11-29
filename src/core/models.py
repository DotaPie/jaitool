# ---------------------------------------------------------------------------
# The model foundation every domain entity builds on.
# BaseModel adds soft delete, history and the audit stamps; the mixins add a picture and custom fields.
# Also the shared rows: SystemSettings (one row), ActivityLog, Attachment, GalleryImage, FieldSchema,
# DefaultThumbnail.
# ---------------------------------------------------------------------------
from datetime import time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.apps import apps
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from simple_history.models import HistoricalRecords

from . import attachments, crypto, custom_fields, gallery, images
from .middleware import get_current_user, request_cache


# ---------------------------------------------------------------------------
# System settings
# ---------------------------------------------------------------------------

# A callable, so a migration stores no fixed zone.
def default_time_zone():
    return settings.TIME_ZONE


# Every day. A callable, or every row would share one list.
def default_weekdays():
    return list(range(7))


# Falls back to the server's zone, or an unknown name would 500 every page that prints a date.
def as_zone(name):
    try:
        return ZoneInfo(name or settings.TIME_ZONE)
    except (KeyError, ValueError):
        return ZoneInfo(settings.TIME_ZONE)


class SystemSettings(models.Model):
    class DecimalSeparator(models.TextChoices):
        DOT = ".", "0.5"
        COMMA = ",", "0,5"

    default_item_location = models.ForeignKey(
        "inventory.Location",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name=_("warehouse location for new items"),
    )
    decimal_separator = models.CharField(
        _("decimal separator"),
        max_length=1,
        choices=DecimalSeparator.choices,
        default=DecimalSeparator.DOT,
    )

    # Capped at 4: the money columns store four decimals.
    price_decimals = models.PositiveSmallIntegerField(
        _("price decimals"),
        choices=[(0, "1"), (1, "1.1"), (2, "1.12"), (3, "1.123"), (4, "1.1234")],
        default=2,
    )
    currency_symbol = models.CharField(
        _("currency symbol"),
        max_length=8,
        default="€",
    )
    default_vat_rate = models.DecimalField(
        _("default VAT rate (%)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        default=Decimal("23"),
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    # No choices: 480-odd zones would be copied into every migration. The form owns the list.
    time_zone = models.CharField(
        _("time zone"),
        max_length=64,
        default=default_time_zone,
    )

    class DateFormat(models.TextChoices):
        YMD = "YYYY-MM-DD", "2026-12-31"
        YDM = "YYYY-DD-MM", "2026-31-12"
        DMY = "DD.MM.YYYY", "31.12.2026"
        DMY_SLASH = "DD/MM/YYYY", "31/12/2026"
        MDY = "MM.DD.YYYY", "12.31.2026"
        MDY_SLASH = "MM/DD/YYYY", "12/31/2026"
        DMMMY = "DD MMM YYYY", "31 Dec 2026"

    date_format = models.CharField(
        _("date format"),
        max_length=11,
        choices=DateFormat.choices,
        default=DateFormat.YMD,
    )

    class TimeFormat(models.TextChoices):
        H24 = "24h", "14:30"
        H24S = "24hs", "14:30:15"
        H12 = "12h", "2:30 PM"
        H12S = "12hs", "2:30:15 PM"

    time_format = models.CharField(
        _("time format"),
        max_length=4,
        choices=TimeFormat.choices,
        default=TimeFormat.H24,
    )

    location_maps_enabled = models.BooleanField(
        _("location maps"),
        default=True,
    )

    update_check_enabled = models.BooleanField(
        _("update check"),
        default=True,
    )

    qr_sign_in_limited = models.BooleanField(
        _("limit QR sign-in session"),
        default=False,
    )

    class SessionUnit(models.TextChoices):
        HOURS = "hours", _("hours")
        DAYS = "days", _("days")

    qr_sign_out_after_n = models.PositiveSmallIntegerField(
        _("sign out after"),
        default=24,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    qr_sign_out_after_unit = models.CharField(
        _("session unit"),
        max_length=8,
        choices=SessionUnit.choices,
        default=SessionUnit.HOURS,
    )

    class TwoFactor(models.TextChoices):
        OFF = "off", _("Off")
        OPTIONAL = "optional", _("Optional")
        REQUIRED = "required", _("Required")

    two_factor = models.CharField(
        _("two-factor authentication"),
        max_length=8,
        choices=TwoFactor.choices,
        default=TwoFactor.OFF,
    )

    allow_faulty_in_assembly = models.BooleanField(
        _("allow faulty items in assemblies"),
        default=False,
    )
    allow_reserved_in_assembly = models.BooleanField(
        _("allow reserved items in assemblies"),
        default=False,
    )
    allow_retired_in_assembly = models.BooleanField(
        _("allow retired items in assemblies"),
        default=False,
    )

    # Always read and written through labels.spec_from, so a new option needs no data migration.
    label_spec = models.JSONField(default=dict, blank=True, editable=False)

    # Read through alerts.levels, which fills in the defaults.
    overview_levels = models.JSONField(default=dict, blank=True, editable=False)

    class Unit(models.TextChoices):
        DAYS = "days", _("days")
        WEEKS = "weeks", _("weeks")
        MONTHS = "months", _("months")

    class Repeat(models.TextChoices):
        ON = "on", _("run on")
        EVERY = "every", _("run every")

    class RepeatUnit(models.TextChoices):
        DAYS = "days", _("day(s)")
        WEEKS = "weeks", _("week(s)")
        MONTHS = "months", _("month(s)")

    backup_auto_enabled = models.BooleanField(
        _("automatic backups"),
        default=True,
    )
    backup_auto_since = models.DateTimeField(null=True, blank=True, editable=False)
    backup_repeat = models.CharField(
        _("backup repeat"),
        max_length=8,
        choices=Repeat.choices,
        default=Repeat.ON,
    )
    backup_weekdays = models.JSONField(_("backup days"), default=default_weekdays)
    backup_every_n = models.PositiveSmallIntegerField(
        _("run backup every"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    backup_every_unit = models.CharField(
        _("backup unit"),
        max_length=8,
        choices=RepeatUnit.choices,
        default=RepeatUnit.DAYS,
    )
    backup_time = models.TimeField(
        _("time of backup"),
        default=time(3, 0),
    )
    backup_keep = models.PositiveSmallIntegerField(
        _("max automatic backups"),
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(1000)],
    )

    cleanup_auto_enabled = models.BooleanField(
        _("automatic cleanup"),
        default=True,
    )
    cleanup_after_n = models.PositiveSmallIntegerField(
        _("delete after"),
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    cleanup_after_unit = models.CharField(
        _("age unit"),
        max_length=8,
        choices=Unit.choices,
        default=Unit.DAYS,
    )
    cleanup_repeat = models.CharField(
        _("cleanup repeat"),
        max_length=8,
        choices=Repeat.choices,
        default=Repeat.ON,
    )
    cleanup_weekdays = models.JSONField(_("cleanup days"), default=default_weekdays)
    cleanup_every_n = models.PositiveSmallIntegerField(
        _("run cleanup every"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    cleanup_every_unit = models.CharField(
        _("cleanup unit"),
        max_length=8,
        choices=RepeatUnit.choices,
        default=RepeatUnit.DAYS,
    )
    cleanup_time = models.TimeField(
        _("time of cleanup"),
        default=time(3, 0),
    )

    # Stamped with an UPDATE, never save(), so a machine stamp writes no history row.
    cleanup_last_run = models.DateField(null=True, blank=True, editable=False)

    # Stamped the same way, once a minute by every scheduler thread.
    scheduler_last_tick = models.DateTimeField(null=True, blank=True, editable=False)

    class SmtpSecurity(models.TextChoices):
        SSL = "ssl", "SSL/TLS"
        STARTTLS = "starttls", "STARTTLS"
        NONE = "none", "-"

    email_enabled = models.BooleanField(_("email"), default=False)
    smtp_host = models.CharField(_("SMTP host"), max_length=255, blank=True)
    smtp_port = models.PositiveIntegerField(
        _("SMTP port"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(65535)],
    )
    smtp_security = models.CharField(
        _("security"),
        max_length=8,
        choices=SmtpSecurity.choices,
        default=SmtpSecurity.SSL,
    )
    smtp_username = models.CharField(_("username"), max_length=255, blank=True)

    # Kept out of history and never rendered back into the form.
    smtp_password = crypto.SealedField(_("password"), blank=True)
    email_from = models.EmailField(_("from address"), blank=True)
    summary_repeat = models.CharField(
        _("summary repeat"),
        max_length=8,
        choices=Repeat.choices,
        default=Repeat.ON,
    )
    summary_weekdays = models.JSONField(_("summary days"), default=default_weekdays)
    summary_every_n = models.PositiveSmallIntegerField(
        _("send summary every"),
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    summary_every_unit = models.CharField(
        _("summary unit"),
        max_length=8,
        choices=RepeatUnit.choices,
        default=RepeatUnit.DAYS,
    )
    summary_time = models.TimeField(_("time of summary"), default=time(7, 0))

    # Stamped like cleanup_last_run.
    summary_last_run = models.DateField(null=True, blank=True, editable=False)

    history = HistoricalRecords(excluded_fields=["smtp_password"])

    class Meta:
        verbose_name = _("system settings")
        verbose_name_plural = _("system settings")

    def __str__(self):
        return "System settings"

    @property
    def qr_session_limit(self):
        return timedelta(**{self.qr_sign_out_after_unit: self.qr_sign_out_after_n})

    def save(self, *args, **kwargs):
        self.pk = 1

        # Stamped on, cleared off, so switching back on starts a fresh cycle.
        if not self.backup_auto_enabled:
            self.backup_auto_since = None
        elif self.backup_auto_since is None:
            self.backup_auto_since = timezone.now()
        super().save(*args, **kwargs)
        cache = request_cache()
        if cache is not None:
            cache["system_settings"] = self

    # Cached per request, so an edit form must take its own row: a rejected POST writes onto it.
    @classmethod
    def load(cls):
        cache = request_cache()
        if cache is not None and "system_settings" in cache:
            return cache["system_settings"]
        obj, _created = cls.objects.get_or_create(pk=1)
        if cache is not None:
            cache["system_settings"] = obj
        return obj


def price_decimals():
    return SystemSettings.load().price_decimals


def round_price(value):
    if value is None:
        return None
    return Decimal(str(value)).quantize(Decimal(1).scaleb(-price_decimals()), rounding=ROUND_HALF_UP)


# ---------------------------------------------------------------------------
# Activity log
# ---------------------------------------------------------------------------

class ActivityLog(models.Model):
    class Verb(models.TextChoices):
        CREATED = "created", _("created")
        EDITED = "edited", _("edited")
        DELETED = "deleted", _("deleted")
        RESTORED = "restored", _("restored")
        ASSIGNED = "assigned", _("assigned")
        QR_AUTH = "qr_auth", _("QR Auth")
        SIGNED_IN = "signed_in", _("signed in")
        SIGNED_OUT = "signed_out", _("signed out")
        DOWNLOADED = "downloaded", _("downloaded")

    created_at = models.DateTimeField(auto_now_add=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    # Stored, not read through actor: a deleted account's row is gone, and its rows must still name it.
    actor_email = models.CharField(max_length=254, blank=True, default="")
    verb = models.CharField(max_length=32, choices=Verb.choices)
    entity_type = models.CharField(max_length=32)
    entity_id = models.PositiveBigIntegerField()
    entity_label = models.CharField(max_length=255)

    # A key of core.activity.MESSAGES, never a sentence: render_activity words it for each viewer.
    message = models.CharField(max_length=64)
    params = models.JSONField(default=dict, blank=True)
    target_type = models.CharField(max_length=32, blank=True, default="")
    target_id = models.PositiveBigIntegerField(null=True, blank=True)
    target_label = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["entity_type", "entity_id", "-created_at"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"{self.entity_type}#{self.entity_id} {self.verb}"

    def save(self, *args, **kwargs):
        if self.actor is not None and not self.actor_email:
            self.actor_email = self.actor.email
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Pictures
# ---------------------------------------------------------------------------

def entity_image_upload_to(instance, filename):
    return f"images/{instance._meta.model_name}/{instance.pk}/{filename}"


# Put first in the bases, so its save runs before BaseModel's.
class ImageDerivativesMixin:
    @classmethod
    def from_db(cls, db, field_names, values, *, fetch_mode=None):
        obj = super().from_db(db, field_names, values, fetch_mode=fetch_mode)
        obj._stored_image = obj.image.name if "image" in field_names else None
        return obj

    def save(self, *args, **kwargs):
        # Inserted first: the upload folder is named after the row's id, which an INSERT has not minted.
        if self.pk is None and self.image:
            pending, self.image = self.image, None
            super().save(*args, **kwargs)
            self.image = pending
            images.sync_derivatives(self)
            super().save(update_fields=["image"])
        else:
            images.sync_derivatives(self)
            super().save(*args, **kwargs)
        self._stored_image = self.image.name if self.image else None

    @property
    def thumb_url(self):
        return images.thumb_url(self.image)


class ImageMixin(ImageDerivativesMixin, models.Model):
    image = models.ImageField(
        _("thumbnail"), upload_to=entity_image_upload_to, blank=True, null=True
    )

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# Default thumbnails
# A list without blueprints keeps one picture its new rows take by name, as an item takes its blueprint's.
# Rows still showing the old default follow a change, and so do rows with no picture at all.
# ---------------------------------------------------------------------------

# Keyed as the list's Import button is: (model, rows of that list).
DEFAULT_THUMBNAIL_LISTS = {
    "category": ("inventory.Category", {}),
    "partner": ("inventory.Partner", {}),
    "location": ("inventory.Location", {}),
    "customer": ("inventory.Customer", {}),
    "invoice": ("inventory.Invoice", {}),
    "maintenance": ("inventory.Maintenance", {}),
    "user": ("accounts.User", {}),
}


def default_thumbnail_upload_to(instance, filename):
    return f"images/default/{instance.key}/{filename}"


class DefaultThumbnail(ImageDerivativesMixin, models.Model):
    key = models.CharField(max_length=32, unique=True)
    image = models.ImageField(_("thumbnail"), upload_to=default_thumbnail_upload_to, blank=True, null=True)

    @classmethod
    def image_for(cls, key):
        row = cls.objects.filter(key=key).first()
        return row.image if row is not None and row.image else None

    # Deleted rows follow too, so a restored one matches its list.
    def save(self, *args, **kwargs):
        old = None if self._state.adding else (
            type(self).objects.filter(pk=self.pk).values_list("image", flat=True).first())
        with transaction.atomic():
            super().save(*args, **kwargs)
            old, new = old or "", self.image.name if self.image else ""
            self.followed = 0
            if old == new:
                return
            label, narrow = DEFAULT_THUMBNAIL_LISTS[self.key]
            model = apps.get_model(label)
            match = models.Q(image=old) if old else (models.Q(image="") | models.Q(image__isnull=True))
            for row in model.all_objects.filter(match, **narrow):
                row.image = new or None
                row.save()
                self.followed += 1


# Put first in the bases. A form sets adopt_default_thumbnail to False when its picker was emptied.
class DefaultThumbnailMixin:
    def thumbnail_key(self):
        return self._meta.model_name

    def save(self, *args, **kwargs):
        if self._state.adding and not self.image and getattr(self, "adopt_default_thumbnail", True):
            name = (DefaultThumbnail.objects.filter(key=self.thumbnail_key())
                    .exclude(image="").values_list("image", flat=True).first())
            if name:
                self.image = name
                self._stored_image = name
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Custom fields
# ---------------------------------------------------------------------------

# Put first in the bases. Every list search over such a model must include search_text.
class CustomFieldsMixin(models.Model):
    field_values = models.JSONField(default=dict, blank=True)
    search_text = models.TextField(editable=False, blank=True, default="")

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        self.search_text = custom_fields.build_search_text(self.field_values)
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Base model
# ---------------------------------------------------------------------------

class SoftDeleteQuerySet(models.QuerySet):
    # One UPDATE: no history rows, no save(). The delete views loop over instances instead.
    def delete(self, batch=None):
        stamp = {"deleted_at": timezone.now(), "delete_batch": batch}
        user = get_current_user()
        if user is not None and getattr(user, "is_authenticated", False):
            stamp["deleted_by"] = user
        return self.update(**stamp)

    def hard_delete(self):
        return super().delete()

    def alive(self):
        return self.filter(deleted_at__isnull=True)

    def dead(self):
        return self.filter(deleted_at__isnull=False)


class AliveManager(models.Manager):
    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).filter(deleted_at__isnull=True)


class AllManager(models.Manager):
    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db)


class BaseModel(models.Model):
    # Unique among live rows ignoring case: indexed as Upper(field), which __iexact compiles to.
    NAME_FIELD = "name"

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )
    deleted_at = models.DateTimeField(null=True, blank=True, editable=False)
    deleted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )
    delete_batch = models.UUIDField(null=True, blank=True, editable=False, db_index=True)
    note = models.TextField(_("note"), blank=True, default="")

    objects = AliveManager()
    all_objects = AllManager()

    history = HistoricalRecords(inherit=True)

    class Meta:
        abstract = True

    @property
    def is_deleted(self):
        return self.deleted_at is not None

    def save(self, *args, **kwargs):
        user = get_current_user()
        if user is not None and getattr(user, "is_authenticated", False):
            if self._state.adding and self.created_by_id is None:
                self.created_by = user
            self.updated_by = user
        super().save(*args, **kwargs)

    # A bulk path passes one batch id for all its rows (views._delete_batch); none means a single delete.
    def delete(self, using=None, keep_parents=False, batch=None):
        user = get_current_user()
        self.deleted_at = timezone.now()
        self.deleted_by = user if user is not None and getattr(user, "is_authenticated", False) else None
        self.delete_batch = batch
        self.save(using=using)

    def hard_delete(self, using=None, keep_parents=False):
        super().delete(using=using, keep_parents=keep_parents)

    def restore(self):
        self.deleted_at = None
        self.deleted_by = None
        self.delete_batch = None
        self.save()


# ---------------------------------------------------------------------------
# Attachments and gallery
# ---------------------------------------------------------------------------

class Attachment(BaseModel):
    entity_type = models.CharField(max_length=32)
    entity_id = models.PositiveBigIntegerField()
    file = models.FileField(_("file"), upload_to=attachments.attachment_path, max_length=255)

    # Storage renames a file on a collision, so the uploaded name is kept here or lost.
    original_name = models.CharField(_("file name"), max_length=255)

    # Comes from the browser, so display only: the download view never echoes it.
    content_type = models.CharField(max_length=128, blank=True, default="")

    # Stamped at upload: reading it back per render is a round-trip on Blob storage.
    size = models.PositiveBigIntegerField(default=0)

    class Meta:
        ordering = ["-id"]
        indexes = [models.Index(fields=["entity_type", "entity_id", "-id"])]
        verbose_name = _("attachment")
        verbose_name_plural = _("attachments")

    def __str__(self):
        return self.original_name

    @property
    def icon(self):
        return attachments.icon_for(self.original_name)


class GalleryImage(BaseModel):
    entity_type = models.CharField(max_length=32)
    entity_id = models.PositiveBigIntegerField()
    file = models.FileField(_("image"), upload_to=gallery.gallery_path, max_length=255)
    thumb = models.FileField(upload_to=gallery.thumb_path, max_length=255, blank=True)

    # Storage renames a file on a collision, so the uploaded name is kept here or lost.
    original_name = models.CharField(_("file name"), max_length=255)
    content_type = models.CharField(max_length=128, blank=True, default="")
    size = models.PositiveBigIntegerField(default=0)
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)

    class Meta:
        # Oldest first, unlike every other list: the grid ends with the "+" card, where an upload lands.
        ordering = ["id"]
        indexes = [models.Index(fields=["entity_type", "entity_id", "id"])]
        verbose_name = _("gallery image")
        verbose_name_plural = _("gallery images")

    def __str__(self):
        return self.original_name

    @property
    def thumb_size(self):
        cap = gallery.THUMB_MAX
        if not self.width or not self.height:
            return cap, cap
        scale = min(1, cap / max(self.width, self.height))
        return max(1, round(self.width * scale)), max(1, round(self.height * scale))

    def save(self, *args, **kwargs):
        if self.file and not self.thumb:
            # Whatever Pillow or storage raises about one file, the answer is no thumbnail.
            try:
                content, name, (w, h) = images.thumbnail(
                    self.file.file, self.file.name, gallery.THUMB_MAX)
            except Exception:
                pass
            else:
                self.thumb.save(name, content, save=False)
                self.width, self.height = w, h

                # Extended, or a caller naming its fields would throw this derivative away.
                fields = kwargs.get("update_fields")
                if fields is not None:
                    kwargs["update_fields"] = list(fields) + ["thumb", "width", "height"]
        super().save(*args, **kwargs)


# ---------------------------------------------------------------------------
# Field schemas
# ---------------------------------------------------------------------------

class FieldSchema(models.Model):
    class Entity(models.TextChoices):
        # Values are model_name. Add any new views._SCHEMA_ENTITIES type here too: a miss fails silently.
        CATEGORY = "category", _("Category")
        PARTNER = "partner", _("Partner")
        LOCATION = "location", _("Location")
        CUSTOMER = "customer", _("Customer")
        INVOICE = "invoice", _("Invoice")
        MAINTENANCE = "maintenance", _("Maintenance")
        USER = "user", _("User")

    entity = models.CharField(max_length=32, choices=Entity.choices, unique=True)
    fields = models.JSONField(default=list, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = _("custom field schema")
        verbose_name_plural = _("custom field schemas")

    def __str__(self):
        return "%s custom fields" % self.get_entity_display()

    @classmethod
    def load(cls, entity):
        return cls.objects.get_or_create(entity=entity)[0]

    @classmethod
    def for_model(cls, model):
        return cls.load(model._meta.model_name)

    @classmethod
    def fields_for(cls, model):
        row = cls.objects.filter(entity=model._meta.model_name).first()
        return (row.fields if row else []) or []
