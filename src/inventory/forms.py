# ---------------------------------------------------------------------------
# The inventory forms: one per entity, plus one per row of each CSV import.
# _UniqueActiveNameMixin holds the unique-name rule and the snapshot every edit's history diff reads.
# _TypeSchemaFieldsMixin renders a reference entity's custom fields as real cf_<key> form fields.
# ---------------------------------------------------------------------------
import re
from decimal import Decimal, InvalidOperation

from django import forms
from django.contrib.auth import get_user_model
from django.core.validators import MinValueValidator
from django.forms.models import model_to_dict
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from accounts import perms
from core import choices, csv_import, custom_fields
from core.forms import ChoiceSlider, LocationSelect, SwitchSelect, SwitchSelectMultiple
from core.images import ImageUploadMixin
from core.models import DefaultThumbnail, FieldSchema, SystemSettings, round_price

from .models import AssemblyBlueprint, DECIMAL_UNITS, GENERATED_TAIL, SYSTEM_UNITS, Assembly, Category, GeneratedNameMixin, Invoice, Item, ItemBlueprint, Location, Maintenance, Partner, name_owner, sentence


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

# The search box: for pickers over rows users keep adding, never for a fixed enum.
SEARCHABLE ={"data-search": "1"}


# ISO only: the date picker posts ISO, and Django's own formats would read 05/10/2026 as May.
class IsoDateField(forms.DateField):
    widget = forms.DateInput(attrs={"data-date": "1"}, format="%Y-%m-%d")
    input_formats = ["%Y-%m-%d"]


# Only where the empty value is invalid; an optional FK keeps a pickable "-".
class PromptSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)

        # str(), since a real choice arrives as a ModelChoiceIteratorValue, not a plain pk.
        if not str(value):
            option["attrs"]["disabled"] = True
        return option


# Only for a form with no Alpine: an Alpine select owns its is-unset, and a second writer would fight.
class GreyPromptSelect(PromptSelect):
    def get_context(self, name, value, attrs):
        ctx = super().get_context(name, value, attrs)
        w = ctx["widget"]
        chosen = w["value"] if isinstance(w["value"], (list, tuple)) else [w["value"]]
        unset = not any(str(v or "") for v in chosen)
        w["attrs"]["data-prompt"] = "1"
        if unset:
            w["attrs"]["class"] = (w["attrs"].get("class", "") + " is-unset").strip()
        return ctx


# data-off lists an option greyed out: never disabled, which the dropdown reads as the hidden prompt.
class OffSelect(forms.Select):
    off = frozenset()

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        if str(value) in self.off:
            option["attrs"]["data-off"] = "1"
        return option


# ---------------------------------------------------------------------------
# Mixins
# ---------------------------------------------------------------------------

class _UniqueActiveNameMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Before _post_clean mutates the instance: changed_data compares raw POST, initial is doctored.
        self._db_snapshot = (
            model_to_dict(self.instance) if self.instance is not None and self.instance.pk else None
        )
        name_field = self.fields[self._meta.model.NAME_FIELD]
        name_field.is_unique = True
        name_field.validators.append(csv_import.not_email)

    @property
    def image_after(self):
        return self._meta.model.NAME_FIELD

    def clean(self):
        cleaned = super().clean()
        model = self._meta.model
        name = cleaned.get(model.NAME_FIELD)
        if not name:
            return cleaned

        # The prefilled "<blueprint> #<next id>" is a guess: left as it is, the real id is generated.
        bp = cleaned.get("blueprint")
        if (issubclass(model, GeneratedNameMixin) and not self.instance.pk and bp is not None
                and re.fullmatch(re.escape(bp.name) + r" #\d+", name, re.IGNORECASE)):
            cleaned[model.NAME_FIELD] = ""
            return cleaned
        why = name_refusal(model, name, self.instance)
        if why:
            self.add_error(model.NAME_FIELD, why)
        return cleaned


# The unique-name rule, also run by a one-row mass edit. A sentence, or None when the name may be used.
def name_refusal(model, name, instance):
    owner = name_owner(model, name, instance.pk)
    if owner is not None:
        return sentence(owner, "taken" if owner is model else "taken_by")
    if (issubclass(model, GeneratedNameMixin) and GENERATED_TAIL.search(name)
            and not (instance.pk and name.lower() == instance.generated_name.lower())):
        return _("A name ending in # and a number is kept for generated names. Leave it blank to get one.")
    return None


class _TypeSchemaFieldsMixin:
    CF_PREFIX = "cf_"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.schema = FieldSchema.fields_for(self._meta.model)
        values = (self.instance.field_values or {}) if self.instance else {}
        for f in self.schema:
            key, ftype = f.get("key"), f.get("type")
            if not key:
                continue
            label, initial = f.get("label") or key, values.get(key)
            name = self.CF_PREFIX + key
            if ftype == "checkbox":
                self.fields[name] = forms.BooleanField(
                    label=label, required=False, initial=bool(initial))
            elif ftype in custom_fields.HAS_OPTIONS:
                opts = f.get("options") or []
                blank = _("None") if ftype == "radio" else "-"
                self.fields[name] = forms.ChoiceField(
                    label=label, required=False,
                    choices=[("", blank)] + [(o, o) for o in opts],
                    widget=SwitchSelect if ftype == "radio" else forms.Select,
                    initial=initial if initial in opts else "")
            elif ftype == "date":
                self.fields[name] = IsoDateField(
                    label=label, required=False, initial=custom_fields.as_date(initial))
            else:
                self.fields[name] = forms.CharField(
                    label=label, required=False, initial=initial or "", max_length=500)
            self.fields[name].is_unique = bool(f.get("unique"))

        # Also under the FORM name, or the history diff cannot name an edited custom field.
        snapshot = getattr(self, "_db_snapshot", None)
        if snapshot is not None:
            for f in self.schema:
                if f.get("key"):
                    # A date as the date its field cleans to, or every save would read as changing it.
                    value = values.get(f["key"])
                    snapshot[self.CF_PREFIX + f["key"]] = (custom_fields.as_date(value)
                                                           if f.get("type") == "date" else value)

    def clean(self):
        cleaned = super().clean()
        raw = {f["key"]: cleaned.get(self.CF_PREFIX + f["key"])
               for f in self.schema if f.get("key")}
        model = self._meta.model

        def taken(key, val):
            qs = model.objects.filter(**{"field_values__%s__iexact" % key: val})
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            return qs.exists()

        for f in self.schema:
            key = f.get("key")
            if not key or f.get("type") != "text":
                continue
            val = raw.get(key)
            if f.get("unique") and val and taken(key, val):
                self.add_error(self.CF_PREFIX + key, sentence(model, "value_taken"))
        self._cf_values = custom_fields.values_from(self.schema, raw)[0] or {}
        return cleaned

    def save(self, commit=True):
        obj = super().save(commit=False)

        # Merge, not replace: a key the schema no longer defines keeps its value. Purging is the schema's job.
        vals = dict(obj.field_values or {})
        vals.update(getattr(self, "_cf_values", {}))
        obj.field_values = vals
        if commit:
            obj.save()
            self.save_m2m()
        return obj


# A new row's picker shows its list's default; emptying it keeps the row without one.
class _DefaultThumbnailMixin(ImageUploadMixin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None and not self.initial.get("image"):
            image = DefaultThumbnail.image_for(self.thumbnail_key())
            if image:
                self.initial["image"] = image

    def thumbnail_key(self):
        return self.instance.thumbnail_key()

    def clean_image(self):
        image = super().clean_image()
        if image is False:
            self.instance.adopt_default_thumbnail = False
        return image


# ---------------------------------------------------------------------------
# Entity forms
# ---------------------------------------------------------------------------

# Edit multiple's Thumbnail: the edit form's checks, on the one picture every ticked row takes.
class BulkThumbnailForm(ImageUploadMixin, forms.Form):
    image = forms.ImageField(required=False)


class DefaultThumbnailForm(ImageUploadMixin, forms.ModelForm):
    class Meta:
        model = DefaultThumbnail
        fields = ["image"]


# "image" in a field list is the whole switch for the thumbnail picker.
class CategoryForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, _UniqueActiveNameMixin, forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "image", "note"]


# The switch has no model field: an empty minimum is off; "alarm" is read only to refuse on-with-none.
class _AlarmMixin:
    alarm_field = ""

    def _arm_alarm(self, step):
        self.fields[self.alarm_field].widget.attrs.update(
            {"class": "amount-input", "min": "0", "step": step, ":disabled": "!alarm"})

    @property
    def alarm_on(self):
        if self.is_bound:
            return "alarm" in self.data
        return self[self.alarm_field].value() not in (None, "")

    def _clean_alarm(self, value):
        if value is None:
            if "alarm" in self.data:
                raise forms.ValidationError(_("Enter a minimum, or switch the alarm off."))
            return None
        if value <= 0:
            raise forms.ValidationError(_("Enter a number above 0, or switch the alarm off."))
        return value


class AssemblyBlueprintForm(ImageUploadMixin, _AlarmMixin, _UniqueActiveNameMixin, forms.ModelForm):
    alarm_field = "min_buildable"

    class Meta:
        model = AssemblyBlueprint
        fields = ["name", "image", "min_buildable", "note"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._arm_alarm("1")

    def clean_min_buildable(self):
        return self._clean_alarm(self.cleaned_data.get("min_buildable"))


# One Role field over the three is_<role> fields; required, as the partner_has_a_role constraint is.
class PartnerForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, _UniqueActiveNameMixin, forms.ModelForm):
    role = forms.MultipleChoiceField(label=_("Role"), choices=Partner.ROLES, initial=["supplier"],
                                     widget=SwitchSelectMultiple)
    field_order = ["name", "image", "role", "note"]

    class Meta:
        model = Partner
        fields = ["name", "image", "note"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial["role"] = self.instance.role

            # Under the form name too, or the history diff cannot name an edited role.
            self._db_snapshot["role"] = self.instance.role

    def clean(self):
        cleaned = super().clean()
        picked, inst = cleaned.get("role"), self.instance
        if not picked:
            return cleaned
        uses = {"supplier": (inst.supplier_in_use, _("Item blueprints or invoices still use it as a supplier. "
                                                     "Remove it there first.")),
                "manufacturer": (inst.manufacturer_in_use, _("Item blueprints or assemblies still use it as a "
                                                             "manufacturer. Remove it there first.")),
                "customer": (inst.customer_in_use, _("Items, assemblies or sale invoices still use it as a "
                                                     "customer. Remove it there first."))}
        dropped = [key for key in inst.role if key not in picked] if inst.pk else []
        why = next((uses[key][1] for key in dropped if uses[key][0]()), None)
        if why:
            self.add_error("role", why)
            return cleaned

        # Set here, before _post_clean, which validates the instance against partner_has_a_role.
        for key, _label in Partner.ROLES:
            setattr(inst, "is_" + key, key in picked)
        return cleaned


class LocationForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, _UniqueActiveNameMixin, forms.ModelForm):
    class Meta:
        model = Location
        fields = ["name", "image", "warehouse", "address", "latitude", "longitude", "note"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # New stock and stock leaving an assembly go to the default, and System settings offers only warehouses.
        if self.instance.pk and self.instance.is_default:
            self.fields["warehouse"].disabled = True


# Two pickers, Supplier and Customer, shown by Type, and whichever the type uses saves as the partner.
class InvoiceForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, _UniqueActiveNameMixin, forms.ModelForm):
    PARTY = {Invoice.Type.PURCHASE: "supplier", Invoice.Type.SALE: "customer"}
    ASSIGN_CHOICES = [
        ("location", _("Location")),
        ("user", _("User")),
    ]
    assign_mode = forms.ChoiceField(
        label=_("Assign to"), choices=ASSIGN_CHOICES, required=False,
        widget=SwitchSelect(attrs={"x-on:change": "assign = $event.target.value"}))

    # Required for its own type only, so clean checks it: a required field would make a CSV carry both columns.
    supplier = forms.ModelChoiceField(label=_("Supplier"), queryset=Partner.objects.filter(is_supplier=True),
                                      required=False, empty_label=_("- Choose a supplier -"),
                                      widget=GreyPromptSelect(attrs=SEARCHABLE))
    customer = forms.ModelChoiceField(label=_("Customer"), queryset=Partner.objects.filter(is_customer=True),
                                      required=False, empty_label=_("- Choose a customer -"),
                                      widget=GreyPromptSelect(attrs=SEARCHABLE))
    field_order = ["name", "image", "type", "supplier", "customer", "assign_mode", "assigned_location",
                   "assigned_user", "date", "payment", "delivery", "note"]

    class Meta:
        model = Invoice
        fields = ["name", "image", "type", "assigned_location", "assigned_user", "date", "payment", "delivery",
                  "note"]
        field_classes = {"date": IsoDateField}
        widgets = {"type": SwitchSelect(attrs={"x-on:change": "type = $event.target.value"}),
                   "assigned_location": LocationSelect(attrs=SEARCHABLE),
                   "assigned_user": forms.Select(attrs=SEARCHABLE),
                   "payment": ChoiceSlider(Invoice.Payment.UNPAID, Invoice.Payment.PAID)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # The slider always posts one of the two, so it never needs the required mark a checkbox would get.
        self.fields["payment"].required = False
        self.fields["payment"].label = _("Paid")

        # A copy's partner arrives as "partner" and goes to the picker its type shows.
        if not self.instance.pk and self.initial.get("partner"):
            self.initial[self.PARTY[self.initial.get("type") or Invoice.Type.PURCHASE]] = self.initial["partner"]

        # Fixed after creation: a purchase's lines bring stock in and a sale's send it out.
        if self.instance.pk:
            self.fields["type"].disabled = True
            party = self.PARTY[self.instance.type]
            self.initial[party] = self.instance.partner_id

            # Under the form name too, or the history diff cannot name a changed partner.
            for name in self.PARTY.values():
                self._db_snapshot[name] = self.instance.partner_id if name == party else None

        for kind, name in self.PARTY.items():
            self.fields[name].marked_required = True
            self.fields[name].show_when = "type === '%s'" % kind

        # A sale's only, and optional: unset, a sale links lots, which leave stock, and nothing that moves.
        user = self.instance.assigned_user_id or self.initial.get("assigned_user")
        self.fields["assign_mode"].initial = "user" if user else "location"
        self.fields["assign_mode"].show_when = "type === 'sale'"
        self.fields["assigned_location"].queryset = Location.objects.filter(warehouse=False)
        self.fields["assigned_user"].queryset = get_user_model().objects.filter(is_active=True)
        for name, mode, label in (("assigned_location", "location", _("Location")),
                                  ("assigned_user", "user", _("User"))):
            self.fields[name].label = label
            self.fields[name].empty_label = "-"
            self.fields[name].show_when = "type === 'sale' && assign === '%s'" % mode
        choices.order_fields(self)

    # Whitelisted: both values go into Alpine state.
    @property
    def alpine(self):
        kind = Invoice.Type.SALE if self["type"].value() == Invoice.Type.SALE else Invoice.Type.PURCHASE
        return "invoiceForm('%s', '%s')" % (kind, "user" if self["assign_mode"].value() == "user" else "location")

    def clean(self):
        cleaned = super().clean()
        kind = cleaned.get("type")
        if kind not in self.PARTY:
            return cleaned
        party = self.PARTY[kind]
        if not cleaned.get(party):
            self.add_error(party, _("Choose a customer.") if party == "customer" else _("Choose a supplier."))
        else:
            self.instance.partner = cleaned[party]

        # The switches only hide what the type or the mode does not use, which still posts what was picked in it.
        for other in self.PARTY.values():
            if other != party:
                cleaned[other] = None
        user = kind == Invoice.Type.SALE and cleaned.get("assign_mode") == "user"
        if not user:
            cleaned["assigned_user"] = None
        if user or kind != Invoice.Type.SALE:
            cleaned["assigned_location"] = None
        return cleaned


class MaintenanceForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, _UniqueActiveNameMixin, forms.ModelForm):
    TARGET_CHOICES = [
        ("assembly", _("Assembly")),
        ("item", _("Individual item")),
    ]
    target_mode = forms.ChoiceField(
        label=_("Serviced"), choices=TARGET_CHOICES, required=False, widget=forms.RadioSelect)

    class Meta:
        model = Maintenance
        fields = ["name", "image", "serviced_assembly", "serviced_item", "status", "completed_on",
                  "maintainer", "maintainer_users", "maintainer_partner", "maintainer_other", "note"]
        field_classes = {"completed_on": IsoDateField}
        widgets = {
            "serviced_assembly": GreyPromptSelect(attrs=SEARCHABLE),
            "serviced_item": GreyPromptSelect(attrs=SEARCHABLE),
            "maintainer_partner": GreyPromptSelect(attrs=SEARCHABLE),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["serviced_assembly"].empty_label = _("- Choose an assembly -")
        self.fields["serviced_item"].empty_label = _("- Choose an item -")
        self.fields["serviced_item"].queryset = self.serviceable_items()
        self.fields["maintainer_partner"].empty_label = _("- Choose a partner -")

        # Every live account, disabled ones included: a record names who did the work back then.
        self.fields["maintainer_users"].queryset = get_user_model().objects.all()
        self.fields["completed_on"].label = _("Completed on")
        if not self.is_bound and not self.initial.get("completed_on"):
            self.initial["completed_on"] = timezone.localdate()
        self.fields["status"].widget.attrs["x-model"] = "status"
        inst = self.instance
        self.fields["target_mode"].initial = (
            self.initial.get("target_mode") or ("item" if inst.serviced_item_id else "assembly"))
        self.custom_names = {self.CF_PREFIX + f["key"] for f in self.schema if f.get("key")}

        # As pks, as clean() returns them: instances and a queryset never compare equal in the diff.
        if self._db_snapshot is not None:
            self._db_snapshot["maintainer_users"] = sorted(
                u.pk for u in self._db_snapshot.get("maintainer_users") or [])
        choices.order_fields(self)

    @staticmethod
    def serviceable_items():
        return Item.objects.select_related("blueprint").filter(
            blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL)

    @property
    def user_ids(self):
        return [str(v) for v in (self["maintainer_users"].value() or [])]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("target_mode") == "item":
            cleaned["serviced_assembly"] = None
            if not cleaned.get("serviced_item"):
                self.add_error("serviced_item", _("Choose an item."))
        else:
            cleaned["serviced_item"] = None
            if not cleaned.get("serviced_assembly"):
                self.add_error("serviced_assembly", _("Choose an assembly."))
        mode = cleaned.get("maintainer")
        users = cleaned.get("maintainer_users") if mode == Maintenance.Maintainer.USERS else None
        if mode == Maintenance.Maintainer.USERS and not users:
            self.add_error("maintainer_users", _("Add at least one user."))
        if mode != Maintenance.Maintainer.PARTNER:
            cleaned["maintainer_partner"] = None
        elif not cleaned.get("maintainer_partner"):
            self.add_error("maintainer_partner", _("Choose a partner."))
        if mode != Maintenance.Maintainer.OTHER:
            cleaned["maintainer_other"] = ""
        elif not (cleaned.get("maintainer_other") or "").strip():
            self.add_error("maintainer_other", _("Type who did the work."))
        cleaned["maintainer_users"] = sorted(u.pk for u in users or [])
        if cleaned.get("status") == Maintenance.Status.DONE:
            if not cleaned.get("completed_on") and not self.has_error("completed_on"):
                self.add_error("completed_on", _("Pick the day it was completed."))
        else:
            cleaned["completed_on"] = None
        return cleaned


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

# No rungs or switches here: they live on the Users list, behind the lockout guard (views._user_block).
class UserAdminForm(_DefaultThumbnailMixin, _TypeSchemaFieldsMixin, forms.ModelForm):
    # An account has no name field for the image picker to sit under.
    image_after = "last_name"

    class Meta:
        model = get_user_model()
        fields = ["email", "first_name", "last_name", "image"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].is_unique = True

    # Only to put the error inline: a conditional UniqueConstraint can raise as a non-field error only.
    def clean_email(self):
        email = self.cleaned_data.get("email")
        if email:
            qs = get_user_model().objects.filter(email__iexact=email)  # objects hides deleted accounts
            if self.instance.pk:
                qs = qs.exclude(pk=self.instance.pk)
            if qs.exists():
                raise forms.ValidationError(_("Another account already uses this email address."))
        return email

# The values are the bool's own spelling, so a stored True or False checks its option with no mapping.
def _role_field(attrs=None):
    return forms.TypedChoiceField(label=_("Role"), choices=[(False, _("User")), (True, _("Admin"))],
                                  coerce=lambda v: v in (True, "True"), initial=False,
                                  widget=SwitchSelect(attrs=attrs))


# Admin is create-only here: a new row can be neither yourself nor the last admin, so it needs no guard.
class UserCreateForm(UserAdminForm):
    is_superuser = _role_field()

    class Meta(UserAdminForm.Meta):
        fields = UserAdminForm.Meta.fields + ["is_superuser"]

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.set_unusable_password()
        if commit:
            obj.save()
            self.save_m2m()
        return obj


# A refused control is a disabled field, which ignores what is posted: the greying IS the server check.
class UserAccessForm(forms.Form):
    is_superuser = _role_field({"@change": "onAdmin($el.value === 'True')"})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for area, label in perms.AREAS:
            self.fields[perms.FIELD[area]] = forms.TypedChoiceField(
                label=label, choices=perms.Level.choices, coerce=int)


class _CellChoiceField(forms.ChoiceField):
    def to_python(self, value):
        return super().to_python(value).strip().lower()


# One CSV row per account: the Permissions tab as words. A blank cell keeps what the account has.
class PermissionImportForm(forms.Form):
    RUNGS = {"none": perms.Level.NONE, "view": perms.Level.VIEW, "edit": perms.Level.EDIT,
             "delete": perms.Level.DELETE}

    email = forms.ModelChoiceField(queryset=get_user_model().objects.all())
    admin = _CellChoiceField(choices=[("true", "true"), ("false", "false")], required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for area, label in perms.AREAS:
            self.fields[area] = _CellChoiceField(label=label, choices=[(k, k) for k in self.RUNGS],
                                                 required=False)


class UserDisableForm(forms.Form):
    disabled = forms.BooleanField(label=_("Disabled"), required=False)


# ---------------------------------------------------------------------------
# Item blueprints
# ---------------------------------------------------------------------------

class ItemBlueprintForm(ImageUploadMixin, _AlarmMixin, _UniqueActiveNameMixin, forms.ModelForm):
    alarm_field = "min_stock"

    class Meta:
        model = ItemBlueprint

        # unit before min_stock: fields clean in this order, and the minimum's rule reads the unit.
        fields = ["name", "image", "category", "manufacturer", "tracking", "unit", "min_stock", "note"]

        # Hidden only to survive a re-render; the view decides the value that is saved.
        widgets = {"tracking": forms.HiddenInput}

    def __init__(self, *args, tracking=None, **kwargs):
        self.lot = tracking == ItemBlueprint.Tracking.LOT
        super().__init__(*args, **kwargs)
        self.fields["category"].empty_label = "-"
        self.fields["category"].widget.attrs.update(SEARCHABLE)
        self.fields["manufacturer"].queryset = Partner.objects.filter(is_manufacturer=True)
        self.fields["manufacturer"].empty_label = "-"
        self.fields["manufacturer"].widget.attrs.update(SEARCHABLE)
        if not self.lot:
            del self.fields["unit"]
        else:
            other = DECIMAL_UNITS - SYSTEM_UNITS[SystemSettings.load().unit_system]

            # The blueprint's own unit stays offered, or saving it would change the unit.
            self.fields["unit"].choices = [(v, label) for v, label in self.fields["unit"].choices
                                           if v not in other or v == self.instance.unit]
        self._arm_alarm("any" if self.lot else "1")
        q = self.instance.min_stock if self.instance.pk else None
        if q is not None:
            self.initial["min_stock"] = (q.quantize(Decimal(1)) if q == q.to_integral_value()
                                         else q.normalize())
        choices.order_fields(self)

    # Amounts are never converted, so 6.5 m would become 6.5 pcs.
    def clean_unit(self):
        unit = self.cleaned_data["unit"]
        if (unit not in DECIMAL_UNITS and self.instance.pk and unit != self.instance.unit
                and self.instance.has_decimal_amounts()):
            raise forms.ValidationError(
                _('"%(unit)s" is counted in whole numbers, but this blueprint has amounts with decimals.')
                % {"unit": unit})
        return unit

    def clean_min_stock(self):
        value = self._clean_alarm(self.cleaned_data.get("min_stock"))
        if value is None or value == value.to_integral_value():
            return value
        if not self.lot:
            raise forms.ValidationError(_("Individual items are counted in whole numbers. Enter an integer."))
        unit = self.cleaned_data.get("unit")
        if unit and unit not in DECIMAL_UNITS:
            raise forms.ValidationError(
                _('"%(unit)s" is counted in whole numbers. Enter an integer.') % {"unit": unit})
        return value


class SourcingForm(forms.Form):
    supplier = forms.ModelChoiceField(queryset=Partner.objects.filter(is_supplier=True))
    lead_time_days = forms.IntegerField(required=False, min_value=0)
    supplier_code = forms.CharField(required=False, max_length=100)


class PriceTierForm(forms.Form):
    min_qty = forms.DecimalField(min_value=0, max_digits=12, decimal_places=3)
    unit_price = forms.DecimalField(required=False, min_value=0)

    def __init__(self, *args, blueprint=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.blueprint = blueprint

    def clean_min_qty(self):
        value = self.cleaned_data["min_qty"]
        if self.blueprint.fractional(value):
            raise forms.ValidationError(_("Enter a whole number."))
        return value

    def clean_unit_price(self):
        price = self.cleaned_data["unit_price"]
        return round_price(price) if price is not None else price


# ---------------------------------------------------------------------------
# Import rows
# ---------------------------------------------------------------------------

class SupplierPriceForm(forms.Form):
    blueprint = forms.ModelChoiceField(queryset=ItemBlueprint.objects.none())
    supplier = forms.ModelChoiceField(queryset=Partner.objects.filter(is_supplier=True))
    lead_time_days = forms.IntegerField(required=False, min_value=0)
    supplier_code = forms.CharField(required=False, max_length=100)
    min_qty = forms.DecimalField(required=False, min_value=1, initial=1)
    unit_price = forms.DecimalField(required=False, min_value=0)

    def __init__(self, *args, blueprints=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["blueprint"].queryset = blueprints

    def clean_unit_price(self):
        price = self.cleaned_data["unit_price"]
        return round_price(price) if price is not None else price

    def clean(self):
        cleaned = super().clean()
        blueprint, min_qty = cleaned.get("blueprint"), cleaned.get("min_qty")
        if blueprint and min_qty is not None and blueprint.fractional(min_qty):
            self.add_error("min_qty", _("Enter a whole number."))
        return cleaned


class CustomFieldForm(forms.Form):
    blueprint = forms.ModelChoiceField(queryset=ItemBlueprint.objects.none())
    label = forms.CharField()
    type = forms.ChoiceField(choices=[(t, t) for t in custom_fields.TYPES], required=False, initial="text")
    options = forms.CharField(required=False)
    unique = forms.BooleanField(required=False)

    def __init__(self, *args, blueprints=None, **kwargs):
        super().__init__(*args, **kwargs)
        if blueprints is None:
            del self.fields["blueprint"]
        else:
            self.fields["blueprint"].queryset = blueprints

    def clean_options(self):
        options = csv_import.split(self.cleaned_data["options"])

        # The Custom fields tab splits its options on commas, so one holding a comma would come apart there.
        if any("," in o for o in options):
            raise forms.ValidationError(_("An option cannot contain a comma."))
        return options


class AssignedBlueprintForm(forms.Form):
    assembly_blueprint = forms.ModelChoiceField(queryset=AssemblyBlueprint.objects.all())
    item_blueprint = forms.ModelChoiceField(queryset=ItemBlueprint.objects.all())
    amount = forms.DecimalField(max_digits=12, decimal_places=3)

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError(_("The amount has to be greater than zero."))
        return amount

    def clean(self):
        cleaned = super().clean()
        blueprint, amount = cleaned.get("item_blueprint"), cleaned.get("amount")
        if blueprint and amount is not None and blueprint.fractional(amount):
            self.add_error("amount", _("Enter a whole number."))
        return cleaned


def _default_warehouse():
    loc = SystemSettings.load().default_item_location
    return loc.pk if loc is not None and loc.warehouse else None


class AssignedItemForm(forms.Form):
    assembly = forms.ModelChoiceField(queryset=Assembly.objects.all())
    item = forms.ModelChoiceField(queryset=Item.objects.all())
    quantity = forms.DecimalField(max_digits=12, decimal_places=3)

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity <= 0:
            raise forms.ValidationError(_("The quantity has to be greater than zero."))
        return quantity


class MissingItemForm(AssignedItemForm):
    field_order = ["assembly", "item_blueprint", "quantity", "warehouse_location"]
    item = None
    item_blueprint = forms.ModelChoiceField(queryset=ItemBlueprint.objects.all())
    warehouse_location = forms.ModelChoiceField(queryset=Location.objects.filter(warehouse=True),
                                                required=False, initial=_default_warehouse)


class InvoiceItemForm(forms.Form):
    invoice = forms.ModelChoiceField(queryset=Invoice.objects.all())

    # Text, not a pick: the item is looked up by views._line_row, a lot or an individual one.
    item_name = forms.CharField(required=False, max_length=300)

    # Text too, looked up by views._line_row among the assemblies a sale can take.
    assembly_name = forms.CharField(required=False, max_length=300)
    blueprint = forms.ModelChoiceField(queryset=ItemBlueprint.objects.all(), required=False)
    description = forms.CharField(required=False, max_length=300)
    quantity = forms.DecimalField(required=False, max_digits=12, decimal_places=3)

    # Which of these a row must fill is decided per template by views._LINE_TEMPLATES.
    unit_price = forms.DecimalField(required=False, min_value=0)

    # Text, not a number: an amount, or a rate when it ends in %, as the VAT popup's Calculate from price.
    vat = forms.CharField(required=False, max_length=30)
    shipping = forms.DecimalField(required=False, min_value=0)
    warehouse_location = forms.ModelChoiceField(queryset=Location.objects.filter(warehouse=True),
                                                required=False, initial=_default_warehouse)

    def clean_quantity(self):
        quantity = self.cleaned_data["quantity"]
        if quantity is not None and quantity <= 0:
            raise forms.ValidationError(_("The quantity has to be greater than zero."))
        return quantity

    def clean_unit_price(self):
        price = self.cleaned_data["unit_price"]
        return round_price(price) if price is not None else price

    def clean_shipping(self):
        price = self.cleaned_data["shipping"]
        return round_price(price) if price is not None else price

    # (amount, None) or (None, rate). Excel in a Slovak locale writes a rate as "20,5 %".
    def clean_vat(self):
        text = self.cleaned_data["vat"].strip()
        if not text:
            return None
        rate = text.endswith("%")
        try:
            value = Decimal(csv_import.decimal(text.removesuffix("%")))
        except InvalidOperation:
            value = None
        if value is None or not value.is_finite() or value < 0:
            raise forms.ValidationError(_("Enter a VAT amount, or a rate such as 20%."))
        if not rate:
            return round_price(value), None
        if value > 100:
            raise forms.ValidationError(_("Enter a VAT rate from 0 to 100 %"))
        return None, value.quantize(Decimal("0.01"))


class ChecklistEntryForm(forms.Form):
    maintenance = forms.ModelChoiceField(queryset=Maintenance.objects.all())
    text = forms.CharField(max_length=300)
    done = forms.BooleanField(required=False)


# ---------------------------------------------------------------------------
# Items and assemblies
# ---------------------------------------------------------------------------

class ItemForm(ImageUploadMixin, _UniqueActiveNameMixin, forms.ModelForm):
    ASSIGN_CHOICES = [
        ("location", _("Location")),
        ("user", _("User")),
    ]
    assign_mode = forms.ChoiceField(
        label=_("Assigned to"), choices=ASSIGN_CHOICES, required=False, widget=forms.RadioSelect
    )

    class Meta:
        model = Item

        # No assembly: membership is managed on the assembly, never here.
        fields = ["blueprint", "name", "image", "quantity", "faulty", "reserved", "retired",
                  "customer", "assigned_location", "assigned_user", "due_date", "note"]
        widgets = {"blueprint": PromptSelect, "assigned_location": LocationSelect}
        field_classes = {"due_date": IsoDateField}

    def __init__(self, *args, tracking=None, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("blueprint", "customer", "assigned_location", "assigned_user"):
            self.fields[name].widget.attrs.update(SEARCHABLE)

        # Scoped here, before validation, so a hand-typed pk from the other section cannot save.
        if tracking:
            self.fields["blueprint"].queryset = ItemBlueprint.objects.filter(tracking=tracking)
        self.fields["blueprint"].widget.attrs["x-model"] = "blueprintId"
        self.fields["name"].widget.attrs.update({":disabled": "multiple", "x-ref": "name"})
        self.next_id = None if self.instance.pk else Item.next_id()
        self.fields["blueprint"].empty_label = _("- Choose a blueprint -")
        self.fields["blueprint"].widget.attrs[":class"] = "{ 'is-unset': !blueprintId }"
        self.fields["quantity"].widget.attrs.update({"min": "0", "step": "1", ":step": "qtyStep"})
        self.fields["quantity"].validators.append(MinValueValidator(0))
        if self.instance and self.instance.pk and self.instance.quantity is not None:
            q = self.instance.quantity
            self.initial["quantity"] = q.quantize(Decimal(1)) if q == q.to_integral_value() else q.normalize()

        # A lot's total moves only through Add/Remove and assembly commit/return, never this form.
        self.quantity_locked = bool(
            self.instance and self.instance.pk and not self.instance.is_individual
        )
        if self.quantity_locked:
            self.fields["quantity"].disabled = True

        # Fixed after creation: the blueprint's custom fields define the shape of field_values.
        if self.instance and self.instance.pk:
            self.fields["blueprint"].disabled = True

        self.fields["assigned_user"].queryset = get_user_model().objects.filter(is_active=True)
        self.fields["assigned_user"].label = _("User")
        self.fields["assigned_user"].empty_label = None
        self.fields["assigned_location"].label = _("Location")
        self.fields["assigned_location"].empty_label = None

        # Disabled for a lot, whose warehouse-only select is in the template, so exactly one value posts.
        self.fields["assigned_location"].widget.attrs.update(
            {":disabled": "!isIndividual", "x-ref": "location", "@change": "pickLocation($el)"})
        self.fields["customer"].queryset = Partner.objects.filter(is_customer=True)
        self.fields["customer"].label = _("Customer")
        self.fields["customer"].empty_label = "-"

        default_loc = SystemSettings.load().default_item_location
        if self.instance and self.instance.pk:
            mode = "user" if self.instance.assigned_user_id else "location"
        else:
            if default_loc is not None:
                self.fields["assigned_location"].initial = default_loc.pk
            mode = "location"
        self.fields["assign_mode"].initial = mode

        if self.instance and self.instance.pk and self.instance.assembly_id:
            self.fields["customer"].disabled = True
            self.initial["customer"] = self.instance.assembly.customer_id
        choices.order_fields(self)

    def clean(self):
        cleaned = super().clean()
        blueprint = cleaned.get("blueprint")
        quantity = cleaned.get("quantity")
        if blueprint:
            if blueprint.is_individual:
                cleaned["quantity"] = None
            else:
                # Per-unit flags mean nothing on a pool, and a hidden checkbox still POSTs.
                cleaned["reserved"] = cleaned["faulty"] = cleaned["retired"] = False
                if quantity is None:
                    if "quantity" not in self.errors:
                        self.add_error("quantity", _("Enter a quantity."))
                elif blueprint.unit not in DECIMAL_UNITS and quantity != quantity.to_integral_value():
                    self.add_error(
                        "quantity",
                        _('"%(unit)s" is counted in whole numbers. Enter an integer.')
                        % {"unit": blueprint.unit},
                    )

        # A member's placement is its assembly's, and the single-target constraint allows one.
        if self.instance.pk and self.instance.assembly_id:
            cleaned["assigned_location"] = None
            cleaned["assigned_user"] = None
            cleaned["due_date"] = None

            # A disabled field posts its initial, so without this the item copies the assembly's customer.
            cleaned["customer"] = None
            return cleaned

        if blueprint and not blueprint.is_individual:
            # A lot sits in a warehouse, held by no user and kept for no customer, even on a hand-made POST.
            cleaned["assigned_user"] = None
            cleaned["due_date"] = None
            cleaned["customer"] = None
            loc = cleaned.get("assigned_location")
            if not loc:
                self.add_error("assigned_location", _("Choose a location."))
            elif not loc.warehouse:
                self.add_error("assigned_location", _("Choose a warehouse location."))
        else:
            mode = cleaned.get("assign_mode") or "location"
            if mode == "user":
                cleaned["assigned_location"] = None
                if not cleaned.get("assigned_user"):
                    self.add_error("assigned_user", _("Choose a user."))
            else:
                cleaned["assigned_user"] = None
                loc = cleaned.get("assigned_location")
                if not loc:
                    self.add_error("assigned_location", _("Choose a location."))
                if not loc or loc.warehouse:
                    cleaned["due_date"] = None
        return cleaned


class AssemblyForm(ImageUploadMixin, _UniqueActiveNameMixin, forms.ModelForm):
    ASSIGN_CHOICES = [
        ("location", _("Location")),
        ("user", _("User")),
    ]

    # Always placed, never unassigned: the members inherit it.
    assign_mode = forms.ChoiceField(
        label=_("Assigned to"), choices=ASSIGN_CHOICES, required=False, widget=forms.RadioSelect
    )

    class Meta:
        model = Assembly
        fields = ["blueprint", "name", "image", "customer", "manufacturer", "status",
                  "assigned_location", "assigned_user", "due_date", "note"]
        widgets = {"blueprint": PromptSelect, "assigned_location": LocationSelect, "status": OffSelect}
        field_classes = {"due_date": IsoDateField}

    def __init__(self, *args, **kwargs):
        self.build_met = kwargs.pop("build_met", True)
        lock_blueprint = kwargs.pop("lock_blueprint", False)
        super().__init__(*args, **kwargs)
        for name in ("blueprint", "customer", "manufacturer", "assigned_location", "assigned_user"):
            self.fields[name].widget.attrs.update(SEARCHABLE)
        self.fields["blueprint"].empty_label = _("- Choose a blueprint -")
        self.fields["blueprint"].widget.attrs["x-model"] = "blueprintId"
        self.fields["blueprint"].widget.attrs[":class"] = "{ 'is-unset': !blueprintId }"
        self.fields["blueprint"].label = _("Blueprint")
        self.fields["manufacturer"].queryset = Partner.objects.filter(is_manufacturer=True)
        self.fields["manufacturer"].label = _("Manufacturer")
        self.fields["manufacturer"].empty_label = "-"
        self.fields["name"].widget.attrs.update({":disabled": "multiple", "x-ref": "name"})
        self.next_id = None if self.instance.pk else Assembly.next_id()

        # A disabled field takes its value from initial, so a copying caller must seed initial["blueprint"].
        if lock_blueprint or (self.instance and self.instance.pk):
            self.fields["blueprint"].disabled = True

        # A new assembly holds nothing yet, so it starts as Not started.
        if self.instance.pk:
            if not self.build_met:
                self.fields["status"].widget.off = {Assembly.Status.COMPLETED} - {self.instance.status}
        else:
            del self.fields["status"]
        self.fields["assigned_user"].queryset = get_user_model().objects.filter(is_active=True)
        self.fields["assigned_user"].label = _("User")
        self.fields["assigned_user"].empty_label = None
        self.fields["assigned_location"].label = _("Location")
        self.fields["assigned_location"].empty_label = None
        self.fields["assigned_location"].widget.attrs.update(
            {"x-ref": "location", "@change": "pickLocation($el)"})
        self.fields["customer"].queryset = Partner.objects.filter(is_customer=True)
        self.fields["customer"].label = _("Customer")
        self.fields["customer"].empty_label = "-"

        if self.instance and self.instance.pk and self.instance.assigned_user_id:
            mode = "user"
        else:
            mode = "location"
            if not (self.instance and self.instance.pk):
                default_loc = SystemSettings.load().default_item_location
                if default_loc is not None:
                    self.fields["assigned_location"].initial = default_loc.pk
        self.fields["assign_mode"].initial = mode
        choices.order_fields(self)

    def clean_status(self):
        status = self.cleaned_data["status"]
        if status in self.fields["status"].widget.off:
            raise forms.ValidationError(_("Some items are still missing."))
        return status

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get("assign_mode") or "location"
        if mode == "user":
            cleaned["assigned_location"] = None
            if not cleaned.get("assigned_user"):
                self.add_error("assigned_user", _("Choose a user."))
        else:
            cleaned["assigned_user"] = None
            loc = cleaned.get("assigned_location")
            if not loc:
                self.add_error("assigned_location", _("Choose a location."))
            if not loc or loc.warehouse:
                cleaned["due_date"] = None
        return cleaned
