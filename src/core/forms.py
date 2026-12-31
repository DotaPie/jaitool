# ---------------------------------------------------------------------------
# The System settings form, and the first-run wizard's cut-down copies of it.
# ---------------------------------------------------------------------------
import zoneinfo
from datetime import datetime

from django import forms
from django.forms.utils import flatatt
from django.utils.dates import WEEKDAYS_ABBR
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from . import alerts, choices, csv_import, schedule
from .models import SystemSettings


# ---------------------------------------------------------------------------
# Schedules
# ---------------------------------------------------------------------------

SCHEDULES = ("backup", "cleanup", "summary")


def schedule_fields(prefix):
    return [prefix + "_repeat", prefix + "_weekdays", prefix + "_every_n", prefix + "_every_unit",
            prefix + "_time"]


def schedule_widgets(prefix):
    return {
        prefix + "_every_n": forms.NumberInput(
            attrs={"min": 1, "max": 365, "class": "amount-input", "x-model": "n"}),
        prefix + "_every_unit": forms.Select(attrs={"x-model": "unit"}),

        # format is mandatory: app.js timePick reads and posts HH:MM only.
        prefix + "_time": forms.TimeInput(
            attrs={"data-time": "", "class": "amount-input", "x-model": "time"}, format="%H:%M"),
    }


# ---------------------------------------------------------------------------
# Time zones
# ---------------------------------------------------------------------------

# The offset right now, never at a fixed date, or a label built in January is an hour out all summer.
def _offset(name):
    total = int(datetime.now(zoneinfo.ZoneInfo(name)).utcoffset().total_seconds())
    return "%s%02d:%02d" % ("-" if total < 0 else "+", abs(total) // 3600, abs(total) % 3600 // 60)


# Etc/* dropped: inverted signs (Etc/GMT+1 is UTC-01:00), and stamp only knows the exact name UTC.
def time_zone_rows():
    names = ["UTC"] + [n for n in sorted(zoneinfo.available_timezones())
                       if "/" in n and not n.startswith("Etc/")]
    return [{"key": n, "offset": _offset(n)} for n in names]


class ZoneSelect(forms.Select):
    def __init__(self, hints, attrs=None):
        super().__init__({**(attrs or {}), "data-search": "1"})
        self.hints = hints

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        hint = self.hints.get(str(value))
        if hint:
            option["attrs"]["data-hint"] = hint
        return option


# ---------------------------------------------------------------------------
# Widgets
# ---------------------------------------------------------------------------

class LevelSelect(forms.Select):
    def __init__(self, attrs=None):
        super().__init__({**(attrs or {}), "data-swatch": "1"})

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        option["attrs"]["data-hint"] = alerts.WHERE.get(str(value), "")
        return option


# data-site marks a non-warehouse location, which holds a due date the way a user does.
class LocationSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        place = getattr(value, "instance", None)
        if place is not None:
            option["attrs"]["data-icons"] = place.select_icons
            if not place.warehouse:
                option["attrs"]["data-site"] = "1"
        return option


class LanguageSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        option["attrs"]["data-icons"] = f"flag-{value}"
        return option


# Rendered here, not from a widget template: the form renderer does not search templates/.
class SwitchSelect(forms.RadioSelect):
    def render(self, name, value, attrs=None, renderer=None):
        chosen = self.format_value(value)

        # Only the widget's own attrs and disabled: the bound field's id would repeat on every radio.
        extra = flatatt({**self.attrs, **({"disabled": True} if (attrs or {}).get("disabled") else {})})
        return format_html('<div class="mode-switch">{}</div>', format_html_join(
            "", '<label class="icon-btn wide"><input type="radio" class="visually-hidden" name="{}" '
                'value="{}"{}{}>{}</label>',
            ((name, v, mark_safe(" checked") if str(v) in chosen else "", extra,
              format_html('<span class="cf-blank">{}</span>', label) if v == "" else label)
             for v, label in self.choices)))


class SliderSelectMultiple(forms.CheckboxSelectMultiple):
    def render(self, name, value, attrs=None, renderer=None):
        chosen = self.format_value(value)
        return format_html('<div class="radio-group stacked">{}</div>', format_html_join(
            "", '<label class="inline">{}<input type="checkbox" name="{}" value="{}"{}></label>',
            ((label, name, v, mark_safe(" checked") if str(v) in chosen else "") for v, label in self.choices)))


# A two-choice field as one slider, on the second; a choice value posted as itself, as a CSV cell is, passes.
class ChoiceSlider(forms.CheckboxInput):
    def __init__(self, off, on, attrs=None):
        super().__init__(attrs, check_test=lambda v: str(v) == on)
        self.off, self.on = off, on

    def format_value(self, value):
        return self.on

    def value_from_datadict(self, data, files, name):
        if data.get(name) in (self.off, self.on):
            return data.get(name)
        return self.on if super().value_from_datadict(data, files, name) else self.off


# Never rendered back, so an empty box means "keep the saved one" and only typing counts as a change.
class SecretField(forms.CharField):
    # new-password, or the browser offers the admin's own sign-in password for the box.
    widget = forms.PasswordInput(attrs={"autocomplete": "new-password"})

    def has_changed(self, initial, data):
        return bool(data)


# ---------------------------------------------------------------------------
# System settings
# ---------------------------------------------------------------------------

class SystemSettingsForm(forms.ModelForm):
    EMAIL_REQUIRED = ("smtp_host", "smtp_port", "email_from")

    smtp_password = SecretField(label=_("password"), required=False, max_length=255)

    class Meta:
        model = SystemSettings
        fields = [
            "time_zone",
            "date_format",
            "time_format",
            "decimal_separator",
            "unit_system",
            "price_decimals",
            "currency_symbol",
            "default_vat_rate",
            "default_item_location",
            "location_maps_enabled",
            "update_check_enabled",
            "qr_sign_in_limited",
            "qr_sign_out_after_n",
            "qr_sign_out_after_unit",
            "two_factor",
            "api_enabled",
            "backup_auto_enabled",
            *schedule_fields("backup"),
            "backup_keep",
            "purge_deleted",
            *schedule_fields("cleanup"),
            "cleanup_after_n",
            "cleanup_after_unit",
            "email_enabled",
            *schedule_fields("summary"),
            "smtp_host",
            "smtp_port",
            "smtp_security",
            "smtp_username",
            "smtp_password",
            "email_from",
        ]
        widgets = {
            "default_item_location": LocationSelect,
            "time_format": SwitchSelect,
            "decimal_separator": SwitchSelect,
            "unit_system": SwitchSelect,
            "price_decimals": SwitchSelect,
            "two_factor": SwitchSelect,
            "qr_sign_in_limited": forms.CheckboxInput(attrs={"x-model": "qr"}),
            "qr_sign_out_after_n": forms.NumberInput(
                attrs={"min": 1, "max": 365, "class": "amount-input"}),
            "backup_auto_enabled": forms.CheckboxInput(attrs={"x-model": "auto"}),
            "backup_keep": forms.NumberInput(
                attrs={"min": 1, "max": 1000, "class": "amount-input"}),
            "default_vat_rate": forms.NumberInput(
                attrs={"min": 0, "max": 100, "step": "0.01", "class": "amount-input"}),
            "purge_deleted": forms.CheckboxInput(attrs={"x-model": "purge"}),
            "cleanup_after_n": forms.NumberInput(
                attrs={"min": 1, "max": 365, "class": "amount-input"}),
            "email_enabled":forms.CheckboxInput(attrs={"x-model": "mail"}),
            "smtp_port": forms.NumberInput(
                attrs={"min": 1, "max": 65535, "class": "amount-input"}),
            "smtp_username": forms.TextInput(attrs={"autocomplete": "off"}),
            **schedule_widgets("backup"),
            **schedule_widgets("cleanup"),
            **schedule_widgets("summary"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for prefix in SCHEDULES:
            self.fields[prefix + "_weekdays"] = forms.TypedMultipleChoiceField(
                choices=list(WEEKDAYS_ABBR.items()), coerce=int, required=False,
                label=self.fields[prefix + "_weekdays"].label)

        # A stored zone the tz database no longer knows is added back, or every save would fail on it.
        rows = time_zone_rows()
        current = self.initial.get("time_zone") or getattr(self.instance, "time_zone", "")
        if current and not any(r["key"] == current for r in rows):
            rows.insert(1, {"key": current, "offset": ""})
        self.fields["time_zone"] = forms.ChoiceField(
            choices=[(r["key"], r["key"]) for r in rows],
            label=self.fields["time_zone"].label,
            widget=ZoneSelect({r["key"]: r["offset"] for r in rows}),
        )
        self.fields["default_item_location"].required = True
        self.fields["default_item_location"].empty_label = None
        self.fields["default_item_location"].widget.attrs["data-search"] = "1"

        # Narrowed here, not by limit_choices_to, which would also reject historical values.
        self.fields["default_item_location"].queryset = choices.ordered(
            self.fields["default_item_location"].queryset.filter(warehouse=True)
        )
        current = alerts.levels(self.instance)
        for key, label, _default in alerts.EVENTS:
            # With the update check off nothing can be newer, so the row is left out and save keeps its level.
            if key == "update" and not self.instance.update_check_enabled:
                continue
            self.fields["alert_" + key] = forms.ChoiceField(
                choices=alerts.LEVELS, label=label, initial=current[key], widget=LevelSelect())

        # A fixed count of dots, never the saved password's length.
        if self.instance.smtp_password:
            self.fields["smtp_password"].widget.attrs["placeholder"] = "\N{BULLET}" * 8

    # Security: the saved password only ever goes to the saved host, or a hijacked session could send it to its own.
    def clean_smtp_password(self):
        typed = self.cleaned_data.get("smtp_password")
        if typed or not self.instance.smtp_password:
            return typed
        host = (self.cleaned_data.get("smtp_host") or "").lower()
        if not host or host == (self.instance.smtp_host or "").lower():
            return self.instance.smtp_password
        if self.cleaned_data.get("smtp_username"):
            raise forms.ValidationError(_("Enter the password again for the new host."))
        return ""

    def clean(self):
        cleaned = super().clean()
        for prefix in SCHEDULES:
            days = prefix + "_weekdays"
            if days not in self.fields:
                continue
            cleaned[days] = sorted(set(cleaned.get(days) or []))
            if (cleaned.get(prefix + "_repeat") == schedule.ON and not cleaned[days]
                    and days not in self.errors):
                self.add_error(days, self.fields[days].error_messages["required"])
        if cleaned.get("email_enabled"):
            for name in self.EMAIL_REQUIRED:
                if name in self.fields and not cleaned.get(name) and name not in self.errors:
                    self.add_error(name, self.fields[name].error_messages["required"])
        if "smtp_username" in self.fields and not cleaned.get("smtp_username"):
            cleaned["smtp_password"] = ""
        return cleaned

    # The typed values after a failed save, else the saved ones.
    def schedule_state(self, prefix):
        days = self[prefix + "_weekdays"].value() or []
        at = self[prefix + "_time"]
        return {
            "repeat": self[prefix + "_repeat"].value(),
            "days": sorted({int(d) for d in days if str(d).isdigit() and int(d) < 7}),
            "n": self[prefix + "_every_n"].value(),
            "unit": self[prefix + "_every_unit"].value(),
            "time": at.field.widget.format_value(at.value()) or "",
        }

    def save(self, commit=True):
        picked = {key: self.cleaned_data["alert_" + key] for key, _label, _default in alerts.EVENTS
                  if "alert_" + key in self.cleaned_data}
        if picked:
            kept = {k: v for k, v in (self.instance.overview_levels or {}).items() if k in alerts.LABELS}
            self.instance.overview_levels = {**kept, **picked}
        return super().save(commit)


# ---------------------------------------------------------------------------
# Setup wizard
# ---------------------------------------------------------------------------

class SetupForm(SystemSettingsForm):
    ASKED = ()

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in list(self.fields):
            if name not in self.ASKED:
                self.fields.pop(name)


class SetupGeneralForm(SetupForm):
    ASKED = ("time_zone", "date_format", "time_format", "decimal_separator", "unit_system", "price_decimals",
             "currency_symbol", "default_vat_rate", "location_name", "location_maps_enabled",
             "update_check_enabled")

    location_name = forms.CharField(
        label=_("first warehouse"),
        max_length=200,
        validators=[csv_import.not_email],
    )


class SetupSecurityForm(SetupForm):
    ASKED = ("qr_sign_in_limited", "qr_sign_out_after_n", "qr_sign_out_after_unit", "two_factor")


class SetupBackupsForm(SetupForm):
    ASKED = ("backup_auto_enabled", *schedule_fields("backup"), "backup_keep")


class SetupCleanupForm(SetupForm):
    ASKED = ("purge_deleted", *schedule_fields("cleanup"), "cleanup_after_n", "cleanup_after_unit")


class SetupEmailForm(SetupForm):
    ASKED = ("email_enabled", *schedule_fields("summary"), "smtp_host", "smtp_port", "smtp_security",
             "smtp_username", "smtp_password", "email_from")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Send test re-renders the page, and a password box that came back empty would save none.
        self.fields["smtp_password"].widget.render_value = True
