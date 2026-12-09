# ---------------------------------------------------------------------------
# The inventory models.
# The schema is FLAT: an assembly holds items, and an assembly blueprint's materials are item blueprints.
# Nothing nests, so nothing needs a recursive walk or a cycle guard, and inherited placement is one hop.
# ---------------------------------------------------------------------------
import re
from decimal import Decimal

from django.conf import settings
from django.contrib.postgres.indexes import GinIndex
from django.db import connection, models, transaction
from django.db.models import F, Q, Value
from django.db.models.functions import Cast, Concat, Floor, Upper
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from core.models import (BaseModel, CustomFieldsMixin, DefaultThumbnailMixin, ImageDerivativesMixin,
                         ImageMixin, SystemSettings, entity_image_upload_to)

SYSTEM_UNITS = {
    SystemSettings.UnitSystem.METRIC: frozenset({"m", "cm", "mm", "kg", "g", "l", "ml"}),
    SystemSettings.UnitSystem.IMPERIAL: frozenset({"ft", "in", "yd", "lb", "oz", "gal", "fl oz"}),
}
DECIMAL_UNITS = frozenset().union(*SYSTEM_UNITS.values())

# A typed name may not end in it (unless it is its own), or it could take a later row's generated name.
GENERATED_TAIL = re.compile(r" #\d+$")


# First in the bases, so the row is named before anything else writes it.
class GeneratedNameMixin:
    @property
    def display_name(self):
        return self.name

    @property
    def generated_name(self):
        return f"{self.blueprint.name} #{self.pk}"

    @property
    def name_is_generated(self):
        return self.name.lower() == self.generated_name.lower()

    @classmethod
    def next_id(cls):
        with connection.cursor() as cur:
            cur.execute("SELECT COALESCE(pg_sequence_last_value("
                        "pg_get_serial_sequence(%s, 'id')::regclass), 0) + 1", [cls._meta.db_table])
            return cur.fetchone()[0]

    def save(self, *args, **kwargs):
        if not self.name:
            if self.pk is None:
                # Drawn first, so the row is still one INSERT and its picture's folder is named right.
                with connection.cursor() as cur:
                    cur.execute("SELECT nextval(pg_get_serial_sequence(%s, 'id'))",
                                [self._meta.db_table])
                    self.pk = cur.fetchone()[0]
                kwargs["force_insert"] = True
            self.name = self.generated_name
        super().save(*args, **kwargs)


# Units still showing the blueprint's name or picture follow a change; deleted ones too, or names collide.
class _BlueprintDefaultsMixin:
    def save(self, *args, **kwargs):
        old = (None if self._state.adding
               else type(self).all_objects.filter(pk=self.pk).values_list("name", "image").first())
        with transaction.atomic():
            super().save(*args, **kwargs)
            if old is None:
                return
            old_name, old_image = old[0], old[1] or ""
            new_image = self.image.name if self.image else ""
            renamed, repictured = old_name != self.name, old_image != new_image
            follow = Q()
            if renamed:
                follow |= Q(_name=F("_stale"))
            if repictured:
                follow |= Q(image=old_image) if old_image else (Q(image="") | Q(image__isnull=True))
            if not follow:
                return
            stale = Upper(Concat(Value(old_name + " #"), Cast("pk", models.TextField()),
                                 output_field=models.TextField()))
            for unit in self.units().annotate(_name=Upper("name"), _stale=stale).filter(follow):
                if renamed and unit._name == unit._stale:
                    unit.name = ""
                if repictured and (unit.image.name or "") == old_image:
                    unit.image = new_image or None
                unit.save()


# ---------------------------------------------------------------------------
# Reference entities
# ---------------------------------------------------------------------------

class Category(DefaultThumbnailMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    name = models.CharField(_("name"), max_length=200)

    class Meta:
        verbose_name = _("category")
        verbose_name_plural = _("categories")
        ordering = ["name"]
        indexes = [GinIndex(fields=["name"], name="category_name_trgm", opclasses=["gin_trgm_ops"])]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_category_name",
                violation_error_message=_("A category with this name already exists."),
            )
        ]

    def __str__(self):
        return self.name


class Partner(DefaultThumbnailMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    # Each key names its is_<key> field and its Role pill's class, state-<key>; a CSV cell lists keys.
    ROLES = (("supplier", _("Supplier")), ("manufacturer", _("Manufacturer")), ("customer", _("Customer")))

    name = models.CharField(_("name"), max_length=200)
    is_supplier = models.BooleanField(_("supplier"), default=True)
    is_manufacturer = models.BooleanField(_("manufacturer"), default=False)
    is_customer = models.BooleanField(_("customer"), default=False)

    class Meta:
        ordering = ["name"]
        indexes = [GinIndex(fields=["name"], name="partner_name_trgm", opclasses=["gin_trgm_ops"])]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_partner_name",
                violation_error_message=_("A partner with this name already exists."),
            ),
            models.CheckConstraint(
                condition=models.Q(is_supplier=True) | models.Q(is_manufacturer=True) | models.Q(is_customer=True),
                name="partner_has_a_role",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def role(self):
        return [key for key, _label in self.ROLES if getattr(self, "is_" + key)]

    @property
    def role_pills(self):
        return [(key, label) for key, label in self.ROLES if getattr(self, "is_" + key)]

    # A join skips the manager, so soft-deleted sourcing rows are excluded by hand.
    def supplier_in_use(self):
        return (ItemBlueprint.objects.filter(supplier_options__supplier=self,
                                             supplier_options__deleted_at__isnull=True).exists()
                or self.invoices.filter(type=Invoice.Type.PURCHASE).exists())

    def manufacturer_in_use(self):
        return self.manufactured_assemblies.exists() or self.manufactured_blueprints.exists()

    def customer_in_use(self):
        return (self.customer_items.exists() or self.customer_assemblies.exists()
                or self.invoices.filter(type=Invoice.Type.SALE).exists())


class Location(DefaultThumbnailMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    name = models.CharField(_("name"), max_length=200)

    # Decimal, not Float, so a typed coordinate round-trips as written; 6 places is ~0.1 m.
    address = models.CharField(_("address"), max_length=300, blank=True)
    latitude = models.DecimalField(
        _("latitude"), max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(
        _("longitude"), max_digits=9, decimal_places=6, null=True, blank=True)
    warehouse = models.BooleanField(_("warehouse location"), default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_location_name",
                violation_error_message=_("A location with this name already exists."),
            )
        ]

    def __str__(self):
        return self.name

    @property
    def is_default(self):
        from core.models import SystemSettings

        return self.pk == SystemSettings.load().default_item_location_id

    # The marks a dropdown puts before the name, as the Locations table's name cell does.
    @property
    def select_icons(self):
        return " ".join(n for n, on in (("star", self.is_default), ("warehouse", self.warehouse)) if on)


# ---------------------------------------------------------------------------
# Item blueprints
# ---------------------------------------------------------------------------

class ItemBlueprint(_BlueprintDefaultsMixin, ImageDerivativesMixin, BaseModel):
    name = models.CharField(_("name"), max_length=200)
    category = models.ForeignKey(
        Category, null=True, blank=True, on_delete=models.SET_NULL, related_name="blueprints",
        verbose_name=_("category"),
    )
    manufacturer = models.ForeignKey(
        Partner, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="manufactured_blueprints", verbose_name=_("manufacturer"))
    image = models.ImageField(_("thumbnail"), upload_to=entity_image_upload_to, blank=True, null=True)

    class Tracking(models.TextChoices):
        INDIVIDUAL = "individual", _("Individual units")
        LOT = "lot", _("By quantity")

    tracking = models.CharField(
        _("tracking"),
        max_length=12,
        choices=Tracking.choices,
        default=Tracking.INDIVIDUAL,
    )

    class Unit(models.TextChoices):
        PIECES = "pcs", _("Pieces (pcs)")
        METRE = "m", _("Metres (m)")
        CENTIMETRE = "cm", _("Centimetres (cm)")
        MILLIMETRE = "mm", _("Millimetres (mm)")
        KILOGRAM = "kg", _("Kilograms (kg)")
        GRAM = "g", _("Grams (g)")
        LITRE = "l", _("Litres (l)")
        MILLILITRE = "ml", _("Millilitres (ml)")
        FOOT = "ft", _("Feet (ft)")
        INCH = "in", _("Inches (in)")
        YARD = "yd", _("Yards (yd)")
        POUND = "lb", _("Pounds (lb)")
        OUNCE = "oz", _("Ounces (oz)")
        GALLON = "gal", _("Gallons (gal)")
        FLUID_OUNCE = "fl oz", _("Fluid ounces (fl oz)")
        ROLL = "roll", _("Rolls")
        SET = "set", _("Sets")

    unit = models.CharField(
        _("unit"),
        max_length=12,
        choices=Unit.choices,
        default=Unit.PIECES,
    )

    # Empty is the low stock alarm switched off; there is no separate flag to disagree with it.
    min_stock = models.DecimalField(_("min. stock"), max_digits=12, decimal_places=3, null=True,
                                    blank=True)

    # The one custom-field schema format, shared with FieldSchema.fields and parsed by core.custom_fields.
    custom_fields = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["name"]
        indexes = [GinIndex(fields=["name"], name="itemblueprint_name_trgm",
                            opclasses=["gin_trgm_ops"])]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_itemblueprint_name",
            ),
        ]

    def __str__(self):
        return self.name

    def units(self):
        return Item.all_objects.filter(blueprint=self)

    @property
    def is_individual(self):
        return self.tracking == self.Tracking.INDIVIDUAL

    # Individual items, and lots in a unit such as pcs, are counted in whole numbers only.
    def fractional(self, amount):
        return ((self.is_individual or self.unit not in DECIMAL_UNITS)
                and amount != amount.to_integral_value())

    # Deleted rows count too: a restore would bring back their decimals.
    def has_decimal_amounts(self):
        stored = ((Item, "quantity", {"blueprint": self}),
                  (ItemPlacement, "quantity", {"item__blueprint": self}),
                  (BlueprintMaterial, "qty", {"item_blueprint": self}),
                  (PriceTier, "min_qty", {"blueprint_supplier__blueprint": self}),
                  (InvoiceLine, "qty", {"blueprint": self}))
        return any(model.all_objects.filter(**{field + "__isnull": False}, **rel)
                   .exclude(**{field: Floor(field)}).exists() for model, field, rel in stored)

    @property
    def kind_icon(self):
        return "icons/lucide/item.html" if self.is_individual else "icons/lucide/lot.html"

    @property
    def kind_label(self):
        return _("Individual item") if self.is_individual else _("Lot item")

    # .all(), not .first(), which would bypass the prefetch cache.
    @property
    def preferred_supplier(self):
        opts = list(self.supplier_options.all())
        return opts[0] if opts else None


class BlueprintSupplier(BaseModel):
    blueprint = models.ForeignKey(
        ItemBlueprint, on_delete=models.CASCADE, related_name="supplier_options"
    )
    supplier = models.ForeignKey(
        Partner, on_delete=models.CASCADE, related_name="blueprint_options"
    )
    supplier_code = models.CharField(_("supplier code"), max_length=100, blank=True, default="")
    lead_time_days = models.PositiveIntegerField(_("lead time (days)"), default=0, blank=True)
    position = models.PositiveIntegerField(pgettext_lazy("sequence", "order"), default=0)

    class Meta:
        ordering = ["blueprint", "position", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["blueprint", "supplier"],
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_blueprint_supplier",
                violation_error_message=_("This supplier is already added for this blueprint."),
            ),
        ]

    def __str__(self):
        return f"{self.blueprint.name} - {self.supplier.name}"


class PriceTier(BaseModel):
    blueprint_supplier = models.ForeignKey(
        BlueprintSupplier,
        on_delete=models.CASCADE,
        related_name="price_tiers",
    )
    min_qty = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("1"))
    unit_price = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)

    class Meta:
        ordering = ["blueprint_supplier", "min_qty"]

    def __str__(self):
        return f"{self.min_qty}+ @ €{self.unit_price}"


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

# A due date is a loan's, so only a user or a non-warehouse location holds one.
def holds_due_date(obj):
    return bool(obj.assigned_user_id or (obj.assigned_location_id and not obj.assigned_location.warehouse))


class Item(GeneratedNameMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    blueprint = models.ForeignKey(ItemBlueprint, on_delete=models.PROTECT, related_name="items",
                                  verbose_name=_("blueprint"))
    name = models.CharField(_("name"), max_length=200, blank=True, default="")
    quantity = models.DecimalField(
        _("quantity"),
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        default=None,
    )

    reserved = models.BooleanField(_("reserved"), default=False)
    faulty = models.BooleanField(_("faulty"), default=False)
    retired = models.BooleanField(_("retired"), default=False)

    customer = models.ForeignKey(
        Partner, null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_items",
        verbose_name=_("customer"),
    )
    assigned_location = models.ForeignKey(
        "Location", null=True, blank=True, on_delete=models.SET_NULL, related_name="items",
        verbose_name=_("assigned location"),
    )
    assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_items",
        verbose_name=_("assigned user"),
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)

    # Individual items only. A member's placement is its assembly's, and it is out of free stock.
    assembly = models.ForeignKey(
        "Assembly", null=True, blank=True, on_delete=models.SET_NULL, related_name="items"
    )

    # A member only: the warehouse it came from or was created for, which is where it returns.
    origin_location = models.ForeignKey(
        "Location", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # Individual items only (a lot's side is InvoiceLine.lot_item). SET_NULL: stock outlives its invoice.
    invoice_line = models.ForeignKey(
        "InvoiceLine", null=True, blank=True, on_delete=models.SET_NULL, related_name="items"
    )

    # The sale it left on; invoice_line is the purchase it came in on.
    sale_line = models.ForeignKey(
        "InvoiceLine", null=True, blank=True, on_delete=models.SET_NULL, related_name="sold_items"
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            GinIndex(fields=["search_text"], name="item_search_trgm", opclasses=["gin_trgm_ops"]),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_item_name",
            ),

            # Live rows only, as a hard delete may empty a trashed row's place. A lot commits via ItemPlacement.
            models.CheckConstraint(
                condition=(
                    models.Q(deleted_at__isnull=False)
                    | models.Q(assigned_location__isnull=False, assigned_user__isnull=True,
                               assembly__isnull=True)
                    | models.Q(assigned_location__isnull=True, assigned_user__isnull=False,
                               assembly__isnull=True)
                    | models.Q(assigned_location__isnull=True, assigned_user__isnull=True,
                               assembly__isnull=False)
                ),
                name="item_single_placement_target",
            ),
        ]

    def __str__(self):
        return self.display_name

    def save(self, *args, adopt_blueprint_image=True, **kwargs):
        # Takes the blueprint picture's NAME, not a copy; _stored_image is primed so nothing re-encodes.
        if (adopt_blueprint_image and self._state.adding and not self.image
                and self.blueprint_id and self.blueprint.image):
            self.image = self.blueprint.image.name
            self._stored_image = self.image

        if not holds_due_date(self):
            self.due_date = None
        super().save(*args, **kwargs)

    @property
    def category(self):
        return self.blueprint.category

    @property
    def is_individual(self):
        return self.blueprint.is_individual

    @property
    def effective_assigned_location(self):
        return self.assembly.assigned_location if self.assembly_id else self.assigned_location

    @property
    def effective_assigned_user(self):
        return self.assembly.assigned_user if self.assembly_id else self.assigned_user

    @property
    def effective_customer(self):
        return self.assembly.customer if self.assembly_id else self.customer

    @property
    def invoice(self):
        return self.invoice_line.invoice if self.invoice_line_id else None


# A slice of a lot committed elsewhere; its on-hand stays on the Item. The views keep the invariants.
class ItemPlacement(BaseModel):
    item = models.ForeignKey(Item, on_delete=models.CASCADE, related_name="placements")
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    assembly = models.ForeignKey("Assembly", on_delete=models.CASCADE, related_name="placements")

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.quantity} @ {self.target_name}"

    @property
    def target_name(self):
        return self.assembly.display_name


# ---------------------------------------------------------------------------
# Assemblies
# ---------------------------------------------------------------------------

class Assembly(GeneratedNameMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    name = models.CharField(_("name"), max_length=200, blank=True, default="")
    blueprint = models.ForeignKey(
        "AssemblyBlueprint", on_delete=models.PROTECT, related_name="assemblies",
        verbose_name=_("blueprint"),
    )
    customer = models.ForeignKey(
        Partner, null=True, blank=True, on_delete=models.SET_NULL, related_name="customer_assemblies",
        verbose_name=_("customer"),
    )
    manufacturer = models.ForeignKey(
        Partner, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="manufactured_assemblies", verbose_name=_("manufacturer"))
    assigned_location = models.ForeignKey(
        "Location", null=True, blank=True, on_delete=models.SET_NULL, related_name="assemblies",
        verbose_name=_("assigned location"),
    )
    assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assigned_assemblies",
        verbose_name=_("assigned user"),
    )
    due_date = models.DateField(_("due date"), null=True, blank=True)

    class Status(models.TextChoices):
        NOT_STARTED = "not_started", _("Not started")
        IN_PROGRESS = "in_progress", _("In progress")
        HALTED = "halted", _("Halted")

        # Picked by hand, and only once every material is in.
        COMPLETED = "completed", _("Completed")

    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.NOT_STARTED)

    # The sale it left on. Its members leave with it, so none of them names the sale.
    sale_line = models.ForeignKey(
        "InvoiceLine", null=True, blank=True, on_delete=models.SET_NULL, related_name="sold_assemblies"
    )

    # Item and pile ids it held when last deleted, so a restore can offer them back.
    contents_at_delete = models.JSONField(default=dict, blank=True, editable=False)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            GinIndex(fields=["search_text"], name="assembly_search_trgm",
                     opclasses=["gin_trgm_ops"]),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_assembly_name",
            ),
            # Live rows only, as on Item.
            models.CheckConstraint(
                condition=(
                    models.Q(deleted_at__isnull=False)
                    | models.Q(assigned_location__isnull=False, assigned_user__isnull=True)
                    | models.Q(assigned_location__isnull=True, assigned_user__isnull=False)
                ),
                name="assembly_single_placement_target",
            ),
        ]

    def __str__(self):
        return self.display_name

    # Mirrors Item.save, flag, due date and all.
    def save(self, *args, adopt_blueprint_image=True, **kwargs):
        if (adopt_blueprint_image and self._state.adding and not self.image
                and self.blueprint_id and self.blueprint.image):
            self.image = self.blueprint.image.name
            self._stored_image = self.image
        if not holds_due_date(self):
            self.due_date = None
        super().save(*args, **kwargs)


class AssemblyBlueprint(_BlueprintDefaultsMixin, BaseModel, ImageMixin):
    name = models.CharField(_("name"), max_length=200)
    custom_fields = models.JSONField(default=list, blank=True)

    # min_stock's rule (empty is off), against Available to build.
    min_buildable = models.PositiveIntegerField(_("min. available to build"), null=True, blank=True)

    class Meta:
        ordering = ["name"]
        indexes = [GinIndex(fields=["name"], name="assemblyblueprint_name_trgm",
                            opclasses=["gin_trgm_ops"])]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="unique_active_assemblyblueprint_name",
                violation_error_message=_("An assembly blueprint with this name already exists."),
            ),
        ]

    def __str__(self):
        return self.name

    def units(self):
        return Assembly.all_objects.filter(blueprint=self)

    @property
    def display_name(self):
        return self.name


class BlueprintMaterial(BaseModel):
    assembly_blueprint = models.ForeignKey(
        AssemblyBlueprint, on_delete=models.CASCADE, related_name="materials"
    )

    # NULL on purpose: history keeps old sub-blueprint materials, and NOT NULL would destroy them.
    item_blueprint = models.ForeignKey(
        ItemBlueprint, null=True, on_delete=models.PROTECT, related_name="used_in_materials"
    )
    qty = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("1"))
    position = models.PositiveIntegerField(pgettext_lazy("sequence", "order"), default=0)

    class Meta:
        ordering = ["assembly_blueprint", "position", "id"]

    def __str__(self):
        return f"{self.qty}x {self.target_name}"

    @property
    def target_name(self):
        return self.item_blueprint.name


# ---------------------------------------------------------------------------
# Invoices
# ---------------------------------------------------------------------------

# Not an accounting system: its total is always its lines' sum, shipping and VAT included.
# A sale never creates stock: it links stock that exists, which goes to its customer, as a purchase's links came in.
class Invoice(DefaultThumbnailMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    class Type(models.TextChoices):
        PURCHASE = "purchase", _("Purchase")
        SALE = "sale", _("Sale")

    name = models.CharField(_("name"), max_length=200, blank=True, default="")
    type = models.CharField(_("type"), max_length=8, choices=Type.choices, default=Type.PURCHASE)
    # A purchase's supplier or a sale's customer; InvoiceForm checks the role, which a row cannot.
    partner = models.ForeignKey(Partner, on_delete=models.PROTECT, related_name="invoices", verbose_name=_("partner"))

    # A sale's only: where the stock it links goes, a non-warehouse location or a user. Unset, it links lots only.
    assigned_location = models.ForeignKey(Location, null=True, blank=True, on_delete=models.SET_NULL,
                                          related_name="+", verbose_name=_("assigned location"))
    assigned_user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                      related_name="+", verbose_name=_("assigned user"))

    # Never created_at: spend per window is about when something was bought.
    date = models.DateField(_("date"), default=timezone.localdate)

    class Payment(models.TextChoices):
        UNPAID = "unpaid", _("Unpaid")
        PAID = "paid", _("Paid")

    class Delivery(models.TextChoices):
        ORDERED = "ordered", _("Ordered")
        TRANSIT = "transit", _("In transit")
        DELIVERED = "delivered", _("Delivered")

    payment = models.CharField(
        _("payment"), max_length=8, choices=Payment.choices, default=Payment.UNPAID)
    delivery = models.CharField(
        _("delivery"), max_length=20, choices=Delivery.choices, default=Delivery.ORDERED)

    class Meta:
        ordering = ["-date", "-id"]
        indexes = [
            GinIndex(fields=["search_text"], name="invoice_search_trgm",
                     opclasses=["gin_trgm_ops"]),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(name=""),
                name="unique_active_invoice_name",
                violation_error_message=_("An invoice with this name already exists."),
            ),
        ]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.name or _("Invoice #%(id)s") % {"id": self.pk}

    @property
    def is_sale(self):
        return self.type == self.Type.SALE


# ---------------------------------------------------------------------------
# A line's kind is what the add that made it did to stock.
# A Create line stays pending until Create pending items mints it, once: removing a line later keeps its stock.
# Adding the same blueprint again merges only into a line of the same Stock state.
# A pending one merges per location, a linked lot per pile.
# ---------------------------------------------------------------------------
class InvoiceLine(BaseModel):
    class Kind(models.TextChoices):
        NEW = "new", _("Create new stock")
        EXISTING = "existing", _("Link existing stock")
        NONSTOCK = "nonstock", _("Non-stock")
        SHIPPING = "shipping", _("Shipping")
        VAT = "vat", _("VAT")

    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    kind = models.CharField(max_length=12, choices=Kind.choices, default=Kind.NEW)
    blueprint = models.ForeignKey(
        ItemBlueprint, null=True, blank=True, on_delete=models.PROTECT,
        related_name="invoice_lines")

    # A sale's line of assemblies, in place of blueprint: one line per assembly blueprint, as for items.
    assembly_blueprint = models.ForeignKey(
        AssemblyBlueprint, null=True, blank=True, on_delete=models.PROTECT, related_name="invoice_lines")
    text = models.CharField(_("description"), max_length=300, blank=True, default="")
    qty = models.DecimalField(max_digits=12, decimal_places=3, null=True, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)

    # Set by the edit view, never a save() hook: a hook cannot tell a user's fix from the app's write.
    price_edited = models.BooleanField(default=False)

    # The rate when added, kept so a later change of the system rate does not reprice old invoices.
    vat_rate = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    lot_item = models.ForeignKey(
        Item, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    pending = models.BooleanField(default=False)

    # Where Create pending items mints a pending line; read only then.
    location = models.ForeignKey(
        Location, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    position = models.PositiveIntegerField(pgettext_lazy("sequence", "order"), default=0)

    class Meta:
        ordering = ["invoice", "position", "id"]

    def __str__(self):
        return self.label

    @property
    def label(self):
        if self.blueprint_id:
            return self.blueprint.name
        if self.assembly_blueprint_id:
            return self.assembly_blueprint.name
        if self.kind == self.Kind.NONSTOCK:
            return self.text
        if self.vat_rate is not None:
            from core.templatetags.formatting import qty
            return "%s %s %%" % (self.get_kind_display(), qty(self.vat_rate))
        return self.get_kind_display()

    # None, never 0, when unpriced, which is why an invoice total has to coalesce rather than add.
    @property
    def line_total(self):
        if self.qty is None or self.unit_price is None:
            return None
        return self.qty * self.unit_price


# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------

# Both targets PROTECT: a deleted unit keeps its service record, and its purge waits for the record.
class Maintenance(DefaultThumbnailMixin, CustomFieldsMixin, BaseModel, ImageMixin):
    name = models.CharField(_("name"), max_length=200, blank=True, default="")
    serviced_assembly = models.ForeignKey(
        Assembly, null=True, blank=True, on_delete=models.PROTECT, related_name="maintenance",
        verbose_name=_("assembly"))

    # Individual items only, enforced by the form's queryset: a lot is a pile, not a unit to service.
    serviced_item = models.ForeignKey(
        Item, null=True, blank=True, on_delete=models.PROTECT, related_name="maintenance",
        verbose_name=_("item"))

    class Status(models.TextChoices):
        PLANNED = "planned", _("Planned")
        IN_PROGRESS = "in_progress", _("In progress")

        # Not "completed": a status is also its row's tint class, and state-completed is the assembly's.
        DONE = "done", _("Completed")

    status = models.CharField(
        _("status"), max_length=16, choices=Status.choices, default=Status.PLANNED)
    completed_on = models.DateField(_("completed on"), null=True, blank=True)

    class Maintainer(models.TextChoices):
        USERS = "users", _("Users")
        PARTNER = "partner", _("Partner")
        OTHER = "other", _("Other")

    maintainer = models.CharField(
        _("maintainer"), max_length=12, choices=Maintainer.choices, default=Maintainer.USERS)
    maintainer_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL, blank=True, related_name="maintenance", verbose_name=_("users"))
    maintainer_partner = models.ForeignKey(
        Partner, null=True, blank=True, on_delete=models.PROTECT, related_name="maintenance",
        verbose_name=_("partner"))
    maintainer_other = models.CharField(
        _("other maintainer"), max_length=200, blank=True, default="")
    checklist = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = _("maintenance record")
        verbose_name_plural = _("maintenance records")
        ordering = ["-id"]
        indexes = [
            GinIndex(fields=["search_text"], name="maintenance_search_trgm",
                     opclasses=["gin_trgm_ops"]),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("name"),
                condition=models.Q(deleted_at__isnull=True) & ~models.Q(name=""),
                name="unique_active_maintenance_name",
                violation_error_message=_("A maintenance record with this name already exists."),
            ),
            models.CheckConstraint(
                condition=(models.Q(serviced_assembly__isnull=False, serviced_item__isnull=True)
                           | models.Q(serviced_assembly__isnull=True, serviced_item__isnull=False)),
                name="maintenance_one_target",
            ),
        ]

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        return self.name or _("Maintenance #%(id)s") % {"id": self.pk}

    @property
    def target(self):
        return self.serviced_assembly if self.serviced_assembly_id else self.serviced_item

    @property
    def progress(self):
        rows = self.checklist or []
        return sum(1 for r in rows if r.get("done")), len(rows)


# ---------------------------------------------------------------------------
# Shared names
# ---------------------------------------------------------------------------

# Names are unique across each pair too; the database enforces one table, so name_owner checks both.
SHARED_NAMES = {Item: Assembly, Assembly: Item,
                ItemBlueprint: AssemblyBlueprint, AssemblyBlueprint: ItemBlueprint}


def name_owner(model, name, exclude_pk=None):
    for owner in (model, SHARED_NAMES.get(model)):
        if owner is None:
            continue
        qs = owner.objects.filter(**{owner.NAME_FIELD + "__iexact": name})
        if owner is model and exclude_pk:
            qs = qs.exclude(pk=exclude_pk)
        if qs.exists():
            return owner
    return None


# ---------------------------------------------------------------------------
# Sentences naming a model
# ---------------------------------------------------------------------------

# Whole sentences per model, never a verbose_name glued in: most are untranslated, and gender changes the rest.
_SENTENCES = {
    "category": {
        "taken": _("Another category already uses this name."),
        "value_taken": _("This value is already used by another category."),
        "missing": _('There is no category "%(value)s".'),
        "refused": _("This category cannot be chosen here."),
        "column": _("Category name"),
    },
    "partner": {
        "taken": _("Another partner already uses this name."),
        "value_taken": _("This value is already used by another partner."),
        "missing": _('There is no partner "%(value)s".'),
        "refused": _("This partner cannot be chosen here."),
        "column": _("Partner name"),
    },
    "location": {
        "taken": _("Another location already uses this name."),
        "value_taken": _("This value is already used by another location."),
        "missing": _('There is no location "%(value)s".'),
        "refused": _("This location cannot be chosen here."),
        "column": _("Location name"),
    },
    "itemblueprint": {
        "taken": _("Another item blueprint already uses this name."),
        "taken_by": _("An item blueprint already uses this name."),
        "missing": _('There is no item blueprint "%(value)s".'),
        "refused": _("This item blueprint cannot be chosen here."),
        "column": _("Item blueprint name"),
    },
    "assemblyblueprint": {
        "taken": _("Another assembly blueprint already uses this name."),
        "taken_by": _("An assembly blueprint already uses this name."),
        "missing": _('There is no assembly blueprint "%(value)s".'),
        "refused": _("This assembly blueprint cannot be chosen here."),
        "column": _("Assembly blueprint name"),
    },
    "item": {
        "taken": _("Another item already uses this name."),
        "taken_by": _("An item already uses this name."),
        "missing": _('There is no item "%(value)s".'),
        "refused": _("This item cannot be chosen here."),
        "column": _("Item name"),
    },
    "assembly": {
        "taken": _("Another assembly already uses this name."),
        "taken_by": _("An assembly already uses this name."),
        "missing": _('There is no assembly "%(value)s".'),
        "refused": _("This assembly cannot be chosen here."),
        "column": _("Assembly name"),
    },
    "invoice": {
        "taken": _("Another invoice already uses this name."),
        "value_taken": _("This value is already used by another invoice."),
        "missing": _('There is no invoice "%(value)s".'),
        "refused": _("This invoice cannot be chosen here."),
        "column": _("Invoice name"),
    },
    "maintenance": {
        "taken": _("Another maintenance record already uses this name."),
        "value_taken": _("This value is already used by another maintenance record."),
        "missing": _('There is no maintenance record "%(value)s".'),
        "refused": _("This maintenance record cannot be chosen here."),
        "column": _("Maintenance record name"),
    },
    "user": {
        "value_taken": _("This value is already used by another user."),
        "missing": _('There is no user "%(value)s".'),
        "refused": _("This user cannot be chosen here."),
        "column": _("User email address"),
    },
}


def sentence(model, key):
    return str(_SENTENCES[model._meta.model_name][key])
