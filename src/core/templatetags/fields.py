# ---------------------------------------------------------------------------
# A locked form field's value as text, as an edit form shows a field it won't let you change.
# ---------------------------------------------------------------------------
from django import forms, template
from django.utils.translation import gettext as _

register = template.Library()


@register.filter
def locked_text(bf):
    value = bf.value()
    if isinstance(bf.field, forms.BooleanField):
        return _("Yes") if value else _("No")
    if isinstance(bf.field, forms.ChoiceField):
        return dict(bf.field.choices).get(value, value)
    return "-" if value in (None, "") else value
