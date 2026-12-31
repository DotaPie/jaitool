# ---------------------------------------------------------------------------
# Account forms: sign in, the setup wizard's first admin, the password pairs, User settings and API tokens.
# ---------------------------------------------------------------------------
from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, SetPasswordForm
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.forms import LanguageSelect, SwitchSelect
from core.images import ImageUploadMixin
from inventory.forms import IsoDateField

from . import perms
from .models import ApiToken, User


class EmailAuthenticationForm(AuthenticationForm):
    error_messages = dict(
        AuthenticationForm.error_messages,
        invalid_login=_("Wrong email or password"),
        inactive=_("Account is disabled"),
    )

    remember = forms.BooleanField(label=_("Remember me"), required=False,
                                  widget=forms.CheckboxInput(attrs={"class": "switch"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = _("Email")
        self.fields["username"].widget = forms.EmailInput(
            attrs={"autofocus": True, "autocomplete": "email"}
        )

    # Only after the right password, and never during a lockout, which exists to stop password guessing.
    def get_invalid_login_error(self):
        if not getattr(self.request, "axes_locked_out", False):
            password = self.cleaned_data.get("password")
            user = User.objects.filter(email__iexact=self.cleaned_data.get("username") or "",
                                       is_active=False).first()

            # Hashed either way, or the time taken would single out a disabled account.
            if user is None:
                User().set_password(password)
            elif user.check_password(password):
                return forms.ValidationError(self.error_messages["inactive"], code="inactive")
        return super().get_invalid_login_error()


# Not a ModelForm: nothing is saved until Finish, and the wizard carries only the password's hash.
class SetupAdminForm(forms.Form):
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(
        attrs={"autofocus": True, "autocomplete": "email"}))
    first_name = forms.CharField(label=_("First name"), max_length=150)
    last_name = forms.CharField(label=_("Last name"), max_length=150)
    password = forms.CharField(label=_("Password"), widget=forms.PasswordInput, min_length=8)
    password2 = forms.CharField(label=_("Repeat password"), widget=forms.PasswordInput)

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        first, again = cleaned.get("password"), cleaned.get("password2")
        if first and again and first != again:
            self.add_error("password2", _("The two passwords do not match."))
        return cleaned


# Deliberately no current-password field, even on your own profile: an admin can reset anybody anyway.
class PasswordPairMixin(forms.ModelForm):
    password = forms.CharField(label=_("New password"), widget=forms.PasswordInput,
                               required=False, min_length=8)
    password2 = forms.CharField(label=_("Repeat new password"), widget=forms.PasswordInput,
                                required=False)

    def clean_password(self):
        password = self.cleaned_data["password"]
        if password:
            validate_password(password, self.instance)
        return password

    def clean(self):
        cleaned = super().clean()
        first, again = cleaned.get("password"), cleaned.get("password2")
        if first and again and first != again:
            self.add_error("password2", _("The two passwords do not match."))
        elif first and not again:
            self.add_error("password2", _("Repeat the new password."))
        elif again and not first and not self.has_error("password"):
            self.add_error("password", _("Enter the new password above as well."))
        return cleaned

    # set_password, never assigning password: that would store the string unhashed.
    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.cleaned_data.get("password"):
            obj.set_password(self.cleaned_data["password"])
        if commit:
            obj.save()
            self.save_m2m()
        return obj


class PasswordSetForm(SetPasswordForm):
    error_messages = {"password_mismatch": _("The two passwords do not match.")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = _("Password")
        self.fields["new_password1"].help_text = ""
        self.fields["new_password2"].label = _("Repeat password")


class PasswordForgotForm(forms.Form):
    email = forms.EmailField(label=_("Email"), widget=forms.EmailInput(
        attrs={"autofocus": True, "autocomplete": "email"}))


class ProfileForm(ImageUploadMixin, PasswordPairMixin, forms.ModelForm):
    DIGEST_PREFIX = "digest_"

    class Meta:
        model = User
        # No email: it is the login, so not even a crafted POST may change it here.
        fields = ["first_name", "last_name", "image", "preferred_language", "theme", "corners",
                  "compact_sidebar", "different_thumbnail_corners", "thumbnail_corners", "sync_page_size",
                  "sync_columns", "remember_filters", "pop_out_thumbnails", "open_rows_in",
                  "export_to_csv", "row_height", "email_digest"]
        widgets = {"compact_sidebar": SwitchSelect, "open_rows_in": SwitchSelect,
                   "export_to_csv": SwitchSelect, "row_height": SwitchSelect,
                   "preferred_language": LanguageSelect}

    def __init__(self, *args, events=(), email_on=True, **kwargs):
        super().__init__(*args, **kwargs)

        # Dropped, not hidden, while there is one language: a hidden field would still be required.
        if len(settings.LANGUAGES) < 2:
            self.fields.pop("preferred_language", None)
        else:
            self.fields["preferred_language"].choices = settings.LANGUAGES
        self.fields["different_thumbnail_corners"].widget.attrs["x-model"] = "thumbs"
        self.fields["email_digest"].widget.attrs["x-model"] = "digest"
        self.fields["email_digest"].disabled = not email_on
        muted = set(self.instance.digest_muted or [])
        self.digest_keys = [e["key"] for e in events]
        for e in events:
            self.fields[self.DIGEST_PREFIX + e["key"]] = forms.BooleanField(
                label=e["label"], required=False, initial=e["key"] not in muted)

    def save(self, commit=True):
        # A muted event this page does not list (a level or a permission changed since) stays muted.
        listed = set(self.digest_keys)
        kept = {k for k in self.instance.digest_muted or [] if k not in listed}
        off = {k for k in listed if not self.cleaned_data.get(self.DIGEST_PREFIX + k)}
        self.instance.digest_muted = sorted(kept | off)
        if not self.cleaned_data.get("remember_filters"):
            for entry in (self.instance.table_prefs or {}).values():
                if isinstance(entry, dict):
                    entry.pop("filters", None)
        return super().save(commit)


class ApiTokenForm(forms.ModelForm):
    class Meta:
        model = ApiToken
        fields = ["name", "expires_on", "enabled"]
        field_classes = {"expires_on": IsoDateField}

    # Each area goes up to the user's own rung, and a token set higher before that rung was lowered shows it.
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is None:
            del self.fields["enabled"]
        for area, label in perms.AREAS:
            own, held = self.instance.user.level(area), self.instance.permissions.get(area)
            self.fields[perms.FIELD[area]] = forms.TypedChoiceField(
                label=label, required=False, coerce=int, empty_value=None,
                initial="" if held is None else min(held, own),
                choices=[("", _("Same as my account")), *[c for c in perms.Level.choices if c[0] <= own]])

    @property
    def permission_fields(self):
        return [self[perms.FIELD[area]] for area, _label in perms.AREAS]

    def clean_expires_on(self):
        day = self.cleaned_data["expires_on"]
        if day is not None and day < timezone.localdate() and "expires_on" in self.changed_data:
            raise forms.ValidationError(_("Pick today or a later day."))
        return day

    def save(self, commit=True):
        picked = {area: self.cleaned_data[perms.FIELD[area]] for area, _label in perms.AREAS}
        self.instance.permissions = {area: level for area, level in picked.items() if level is not None}
        return super().save(commit)
