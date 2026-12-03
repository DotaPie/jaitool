# ---------------------------------------------------------------------------
# The order every dropdown lists its rows in: A-Z, with locations as default, warehouses, the rest.
# Applied where a picker gets its rows, never as Meta.ordering, which would also move every .first().
# ---------------------------------------------------------------------------
from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Case, IntegerField, Value, When

from .models import SystemSettings


def ordered(qs):
    model = qs.model
    if model._meta.model_name == "location":
        default = SystemSettings.load().default_item_location_id
        return qs.annotate(default_rank=Case(When(pk=default, then=Value(0)), default=Value(1),
                                             output_field=IntegerField())
                           ).order_by("default_rank", "-warehouse", "name", "pk")
    if model is get_user_model():
        return qs.order_by("email", "pk")
    if any(f.name == "name" for f in model._meta.concrete_fields):
        return qs.order_by("name", "pk")
    return qs


# Last in a form's __init__: a queryset assigned after it would lose the order.
def order_fields(form):
    for field in form.fields.values():
        if isinstance(field, forms.ModelChoiceField):
            field.queryset = ordered(field.queryset)
