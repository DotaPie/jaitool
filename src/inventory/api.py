# ---------------------------------------------------------------------------
# The API under /api/v1/: the lists, their tabs and their files as JSON, for a program holding an API token.
# A write runs the pages' own forms, import rows and actions, so every rule and History entry is theirs.
# Fields are named as the CSV columns are, and another record is given by its name.
# ApiTokenMiddleware has signed the user in, and AreaGateMiddleware checked the area, before a view here runs.
# ---------------------------------------------------------------------------
import datetime
import json
import os
from decimal import Decimal, InvalidOperation

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models import Model, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.http.request import RawPostDataException
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.datastructures import MultiValueDict
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.csrf import csrf_exempt

from accounts import perms
from core import csv_import, custom_fields, dates, errors, media
from core.activity import entity_label
from core.context_processors import DOCS_URL
from core.http import api_errors
from core.models import Attachment, FieldSchema, GalleryImage

from . import views as pages
from .forms import CustomFieldForm
from .models import (Assembly, AssemblyBlueprint, Invoice, Item, ItemBlueprint, Maintenance, Partner, sentence)

LISTS = [page for page in pages.ENTITY_PAGES if page[1] != "user"]


# ---------------------------------------------------------------------------
# Requests and answers
# ---------------------------------------------------------------------------

# Each error is (field or None, message).
class Refused(Exception):
    def __init__(self, *errors, status=400):
        super().__init__()
        self.errors, self.status = errors, status


# Stands in for the message storage: a page's action refuses with a red toast, and no cookie should carry it.
class _Toasts:
    def __init__(self):
        self.refused = []

    def add(self, level, message, extra_tags=""):
        if level >= messages.ERROR:
            self.refused.append((None, message))

    # Called by MessageMiddleware on the way out.
    def update(self, response):
        return []


# One address, with a function per method. Each runs in a transaction, so a refused request leaves nothing behind.
def _address(body=(), **methods):
    @csrf_exempt
    def view(request, **kwargs):
        run = methods.get("GET" if request.method == "HEAD" else request.method)
        if run is None:
            resp = api_errors([(None, errors.phrase(405))], 405)
            resp["Allow"] = ", ".join(methods)
            return resp
        request._messages = _Toasts()
        try:
            with transaction.atomic():
                return run(request, **kwargs)
        except Refused as e:
            return api_errors(e.errors, e.status)
        except Http404:
            return api_errors([(None, errors.phrase(404))], 404)
        except IntegrityError:
            return api_errors([(None, _("This row clashes with a record that already exists."))], 400)
    view.methods, view.body = methods, body
    return view


class _Json(DjangoJSONEncoder):
    def default(self, value):
        if isinstance(value, Decimal):
            return int(value) if value == value.to_integral_value() else float(value)
        return super().default(value)


def _answer(data, status=200):
    return JsonResponse(data, encoder=_Json, safe=False, status=status, json_dumps_params={"ensure_ascii": False})


def _body(request, shape=dict):
    try:
        data = json.loads(request.body, parse_float=Decimal)
    except (ValueError, RecursionError, RawPostDataException):
        raise Refused((None, _("The body is not valid JSON.")))
    if not isinstance(data, shape):
        raise Refused((None, _("Send a JSON object.") if shape is dict else _("Send a JSON list.")))
    return data


# A JSON value as the text its CSV cell would hold, which the import's readers then take.
def _cell(value, date=False):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, Decimal)):
        return str(value)
    if isinstance(value, list):
        return "|".join(_cell(v) for v in value)

    # PostgreSQL takes no NUL in a text and answers with an error of its own.
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError(_("Enter text, a number, true or false."))
    text = value.strip()
    if not (date and text):
        return text
    try:
        return dates.show(datetime.date.fromisoformat(text))
    except ValueError:
        raise ValueError(_("Enter a date as %(format)s.") % {"format": "YYYY-MM-DD"})


def _cells(data, columns, fields=()):
    names = {c["name"] for c in columns}
    days = ({c["name"] for c in columns if isinstance(c["field"], forms.DateField)}
            | {"cf_" + f["key"] for f in fields if f.get("type") == "date"})
    cells, wrong = {}, []
    for name, value in data.items():
        try:
            if name not in names:
                raise ValueError(_("Unknown field."))
            cells[name] = _cell(value, name in days)
        except ValueError as e:
            wrong.append((name, e))
    if wrong:
        raise Refused(*wrong)
    return cells


# One object of a list a PUT sends; at is its place, such as [2] or [2].prices[0]. Without one it is the body itself.
def _entry(entry, names, at=""):
    if not isinstance(entry, dict):
        raise Refused((at, _("Send a JSON object.")))
    cells, wrong = {}, []
    for name, value in entry.items():
        try:
            if name not in names:
                raise ValueError(_("Unknown field."))
            cells[name] = _cell(value)
        except ValueError as e:
            wrong.append((f"{at}.{name}" if at else name, e))
    if wrong:
        raise Refused(*wrong)
    return cells


def _inner_list(entry, name, at):
    inner = entry.pop(name, None) if isinstance(entry, dict) else None
    if inner is not None and not isinstance(inner, list):
        raise Refused((f"{at}.{name}", _("Send a JSON list.")))
    return inner or []


def _clean(field, name, text):
    try:
        return field.clean(text)
    except ValidationError as e:
        raise Refused(*[(name, message) for message in e.messages])


# Runs a page's own action, so its rules and its History entries are the screen's.
def _press(request, view, data, **kwargs):
    request.method = "POST"
    request.POST = MultiValueDict({name: [value] for name, value in data.items()})
    resp = view(request, **kwargs)
    if request._messages.refused:
        raise Refused(*request._messages.refused)

    # Security: a refusal without a toast must not read as done.
    if resp.status_code >= 400:
        raise Refused((None, perms.WHY_VIEW), status=resp.status_code)


# Locked, so of two programs changing one record the second waits and reads what the first wrote.
def _owned(model, pk):
    return get_object_or_404(pages.entity_model(model).objects.select_for_update(), pk=pk)


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

_RELATED = {
    "item": ("blueprint", "customer", "assigned_location", "assigned_user", "assembly__customer",
             "assembly__assigned_location", "assembly__assigned_user", "assembly__sale_line__invoice",
             "sale_line__invoice"),
    "itemblueprint": ("category", "manufacturer"),
    "assembly": ("blueprint", "customer", "manufacturer", "assigned_location", "assigned_user",
                 "sale_line__invoice"),
    "invoice": ("assigned_location", "assigned_user"),
}


def _rows(model):
    base = {"invoice": pages._invoice_base_qs, "maintenance": pages._maintenance_base_qs}.get(model)
    qs = base() if base else pages.entity_model(model).objects.all()
    if model == "itemblueprint":
        qs = qs.annotate(**pages._stock_annotations())
    return qs.select_related(*_RELATED.get(model, ()), "created_by", "updated_by")


# The import's name for a record's kind of row.
def _kind(obj):
    model = obj._meta.model_name
    if model == "item":
        return obj.blueprint.tracking
    return obj.tracking + "_blueprints" if model == "itemblueprint" else model


def _label(obj):
    return entity_label(obj) if obj is not None else None


# A member's place, customer, due date and sale are its assembly's.
def _holder(obj):
    return pages._in_assembly(obj) or obj


def _customer(obj):
    if isinstance(obj, Invoice):
        return obj.partner.name if obj.is_sale else None
    return _label(_holder(obj).customer)


def _maintainer(obj):
    if obj.maintainer == Maintenance.Maintainer.PARTNER:
        return _label(obj.maintainer_partner)
    if obj.maintainer == Maintenance.Maintainer.OTHER:
        return obj.maintainer_other
    return [u.email for u in obj.maintainer_users.all()]


def _sale_name(obj):
    line = _holder(obj).sale_line
    return _label(line.invoice) if line is not None else None


# The columns no one attribute answers. An unnamed record goes by its shown name, as it does in a CSV.
_READS = {
    "name": entity_label,
    "assigned_to": lambda obj: _label(pages._place(_holder(obj))),
    "due_date": lambda obj: _holder(obj).due_date,
    "customer_name": _customer,
    "supplier_name": lambda obj: None if obj.is_sale else obj.partner.name,
    "serviced": lambda obj: _label(obj.target),
    "maintainer": _maintainer,
}

# What a record tells beside the fields it takes.
_TELLS = {
    "item": lambda obj: {"kind": obj.blueprint.tracking, "unit": None if obj.is_individual else obj.blueprint.unit,
                         "assembly_name": _label(obj.assembly), "sale_name": _sale_name(obj)},
    "itemblueprint": lambda obj: {"kind": obj.tracking, "in_stock": obj.stock, "total": obj.total},
    "assembly": lambda obj: {"sale_name": _sale_name(obj)},
    "invoice": lambda obj: {"total": obj.sort_total},
}


def _read(obj, column):
    reader = _READS.get(column["name"])
    value = reader(obj) if reader else getattr(obj, column["post"])
    if isinstance(value, Model):
        value = entity_label(value)
    return None if value == "" else value


# shared keeps what every row of a list reads alike, as a form per row would be slow.
def _show(request, obj, shared=None):
    shared = {} if shared is None else shared
    model, kind = obj._meta.model_name, _kind(obj)
    if kind not in shared:
        shared[kind] = [c for c in pages._import_columns(kind, obj=obj) if not c["name"].startswith("cf_")]
    if model in ("item", "assembly"):
        fields = obj.blueprint.custom_fields or []
    elif model in pages._SCHEMA_ENTITIES:
        if "fields" not in shared:
            shared["fields"] = FieldSchema.fields_for(type(obj))
        fields = shared["fields"]
    else:
        fields = []
    held = getattr(obj, "field_values", None) or {}
    route = pages._ROUTE_PREFIX[model]
    return {
        "id": obj.pk,
        **{c["name"]: _read(obj, c) for c in shared[kind]},
        **{"cf_" + f["key"]: None if (v := custom_fields.coerce(f, held.get(f["key"]))) == "" else v
           for f in fields if f.get("key")},
        **_TELLS.get(model, lambda _obj: {})(obj),
        "thumbnail": (request.build_absolute_uri(reverse(f"api_{route}_thumbnail", kwargs={"pk": obj.pk}))
                      if obj.image else None),
        "url": request.build_absolute_uri(reverse(pages._PREVIEW_ROUTE[model], args=[obj.pk])),
        "created_on": obj.created_at, "created_by": _label(obj.created_by),
        "edited_on": obj.updated_at, "edited_by": _label(obj.updated_by),
    }


def _shown(request, model, pk, status=200):
    return _answer(_show(request, get_object_or_404(_rows(model), pk=pk)), status)


def _record(request, model, pk):
    return _shown(request, model, pk)


# ---------------------------------------------------------------------------
# Lists
# ---------------------------------------------------------------------------

PAGE_SIZE, MAX_PAGE_SIZE = 50, 200

_SEARCH = {
    "item": pages._item_search_q,
    "itemblueprint": pages._blueprint_search_q,
    "assembly": pages._assembly_search_q,
    "assemblyblueprint": lambda q: pages._text_search_q(q, ["name", "note"]),
    "invoice": pages._invoice_search_q,
    "maintenance": pages._maintenance_search_q,
    "category": lambda q: pages._text_search_q(q, ["name", "note", "search_text"]),
    "partner": lambda q: pages._text_search_q(q, ["name", "note", "search_text"]),
    "location": lambda q: pages._text_search_q(q, ["name", "address", "note", "search_text"]),
}

# A list's filters: what the value may be (bool, any text for None, or one of), then where it is looked for.
_FILTERS = {
    "item": {"kind": (ItemBlueprint.Tracking.values, "blueprint__tracking"),
             "item_blueprint_name": (None, "blueprint__name"),
             "category_name": (None, "blueprint__category__name"),
             "customer_name": (None, "customer__name", "assembly__customer__name"),
             "assigned_to": (None, "assigned_location__name", "assigned_user__email",
                             "assembly__assigned_location__name", "assembly__assigned_user__email"),
             "assembly_name": (None, "assembly__name"),
             "faulty": (bool, "faulty"), "reserved": (bool, "reserved"), "retired": (bool, "retired")},
    "itemblueprint": {"kind": (ItemBlueprint.Tracking.values, "tracking"), "category_name": (None, "category__name"),
                      "manufacturer_name": (None, "manufacturer__name")},
    "assembly": {"assembly_blueprint_name": (None, "blueprint__name"), "customer_name": (None, "customer__name"),
                 "manufacturer_name": (None, "manufacturer__name"), "status": (Assembly.Status.values, "status"),
                 "assigned_to": (None, "assigned_location__name", "assigned_user__email")},
    "invoice": {"type": (Invoice.Type.values, "type"), "partner_name": (None, "partner__name"),
                "payment": (Invoice.Payment.values, "payment"), "delivery": (Invoice.Delivery.values, "delivery")},
    "maintenance": {"serviced": (None, "serviced_assembly__name", "serviced_item__name"),
                    "status": (Maintenance.Status.values, "status")},
    "partner": {"role": ([key for key, _label in Partner.ROLES],)},
    "location": {"warehouse": (bool, "warehouse")},
}


def _filters(model):
    return {"name": (None, "name"), **_FILTERS.get(model, {})}


def _custom_condition(model, name, text):
    if model in ("item", "assembly"):
        blueprints = pages.entity_model(model + "blueprint").objects.values_list("custom_fields", flat=True)
        fields = custom_fields.merge_definitions(blueprints)
    elif model in pages._SCHEMA_ENTITIES:
        fields = FieldSchema.fields_for(pages.entity_model(model))
    else:
        fields = []
    field = next((f for f in fields if "cf_" + (f.get("key") or "") == name), None)
    if field is None:
        raise ValueError(_("Unknown filter."))
    path = "field_values__" + field["key"]
    if field.get("type") != "checkbox":
        return Q(**{path + "__iexact": text})

    # A row saved before the field was added holds no value, which the pages show as No.
    on = csv_import.boolean(text)
    return Q(**{path: on}) | (Q() if on else Q(**{path + "__isnull": True}))


def _condition(model, name, text):
    if name.startswith("cf_"):
        return _custom_condition(model, name, text)
    if name not in _filters(model):
        raise ValueError(_("Unknown filter."))
    allowed, *paths = _filters(model)[name]
    if allowed is bool:
        return Q(**{paths[0]: csv_import.boolean(text)})
    if allowed is not None and text not in allowed:
        raise ValueError(_("Enter one of: %(opts)s.") % {"opts": ", ".join(allowed)})
    if name == "role":
        return Q(**{"is_" + text: True})
    return Q(*[(path + "__iexact", text) for path in paths], _connector=Q.OR)


def _whole(params, name, default, top):
    text = params.pop(name, "") or str(default)
    return _clean(forms.IntegerField(min_value=1, max_value=top), name, text)


def _paged(rows, page, size, show):
    count = rows.count()
    return _answer({"count": count, "page": page, "pages": max(1, -(-count // size)),
                    "results": [show(obj) for obj in rows[(page - 1) * size:page * size]]})


def _list(request, model):
    params = request.GET.dict()
    page, size = _whole(params, "page", 1, 10 ** 6), _whole(params, "size", PAGE_SIZE, MAX_PAGE_SIZE)
    if params.pop("deleted", "") == "true":
        return _deleted(request, model, params, page, size)
    rows, wrong, shared = _rows(model), [], {}
    for name, value in params.items():
        try:
            text = _cell(value)
            if name != "q":
                rows = rows.filter(_condition(model, name, text))
            elif text:
                rows = rows.filter(_SEARCH[model](text))
        except ValueError as e:
            wrong.append((name, e))
    if wrong:
        raise Refused(*wrong)
    return _paged(rows.order_by("-pk"), page, size, lambda obj: _show(request, obj, shared))


# Restore deleted is an admin's page, so what it lists is an admin's here too.
def _deleted(request, model, params, page, size):
    if not request.user.is_superuser:
        raise Refused((None, perms.WHY_VIEW), status=403)
    if params:
        raise Refused(*[(name, _("Unknown filter.")) for name in params])
    rows = pages.entity_model(model).all_objects.filter(deleted_at__isnull=False).select_related("deleted_by")
    return _paged(rows.order_by("-deleted_at", "-pk"), page, size, lambda obj: {
        "id": obj.pk, "name": entity_label(obj), "deleted_on": obj.deleted_at, "deleted_by": _label(obj.deleted_by)})


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def _named(model, data, name):
    try:
        text = _cell(data.get(name))
    except ValueError as e:
        raise Refused((name, e))
    if not text:
        raise Refused((name, forms.Field.default_error_messages["required"]))
    obj = model.objects.filter(name__iexact=text).first()
    if obj is None:
        raise Refused((name, sentence(model, "missing") % {"value": text}))
    return obj


# Returns the import's kind and the custom fields the blueprint gives the new record.
def _new_kind(model, data):
    if model == "item":
        blueprint = _named(ItemBlueprint, data, "item_blueprint_name")
        return blueprint.tracking, blueprint.custom_fields or []
    if model == "assembly":
        return model, _named(AssemblyBlueprint, data, "assembly_blueprint_name").custom_fields or []
    if model != "itemblueprint":
        return model, []
    kinds = ItemBlueprint.Tracking.values
    kind = data.pop("kind", None)
    if kind not in kinds:
        raise Refused(("kind", _("Enter one of: %(opts)s.") % {"opts": ", ".join(kinds)}))
    return kind + "_blueprints", []


def _create(request, model):
    data = _body(request)
    kind, fields = _new_kind(model, data)
    columns = pages._import_columns(kind, fields)
    state = {"made": []}
    wrong = pages._import_row(kind, _cells(data, columns, fields), columns, state)
    if wrong:
        raise Refused(*wrong)
    return _shown(request, model, state["made"][0].pk, 201)


# The forms leave a locked field as it is without a word, which would read as done.
def _locked(obj, form, columns, cells):
    wrong = []
    member = getattr(obj, "assembly_id", None)
    for col in columns:
        name = col["name"]
        if name not in cells or col["field"] is None:
            continue
        if member and name in ("assigned_to", "due_date", "customer_name"):
            wrong.append((name, _("Part of an assembly")))
        elif form.fields[col["post"]].disabled:
            wrong.append((name, _("Change it with a POST to adjust/.") if name == "quantity"
                          else _("This field cannot be changed.")))
    return wrong


# As its Edit page's Save: every field the request leaves out is posted as it stands.
def _save(request, obj, columns, cells, files=None, clear=False):
    kind = _kind(obj)
    before = obj.target if kind == "maintenance" else None
    form = pages._import_form(kind, obj=obj)
    wrong = _locked(obj, form, columns, cells)
    if wrong:
        raise Refused(*wrong)
    data = {bf.name: bf.value() for bf in form if bf.name != "image"}

    # The import checks a row against its own status, type and place, and an edit may leave those out.
    stands = {name: _cell(_read(obj, col)) for col in columns if (name := col["name"]) in ("status", "type", "assigned_to")}
    posted, error = pages._import_modes(kind, {**stands, **cells})
    if error:
        raise Refused((None, error))
    data.update(posted)
    bad = {}
    for col in columns:
        if col["name"] not in cells or col["field"] is None:
            continue
        text, reader = cells[col["name"]], pages._IMPORT_READERS.get(col["name"])
        try:
            posted = reader(col, text) if reader else {col["post"]: pages._import_cell(col["field"], text)}
        except ValueError as e:
            bad[col["name"]] = str(e)
            continue
        data.update({**dict.fromkeys(col["fields"], ""), **posted})
    if clear:
        data["image-clear"] = "on"
    form = pages._import_refusals(pages._import_form(kind, data, obj, files))
    wrong = pages._import_errors(form, columns, bad)
    if wrong:
        raise Refused(*wrong)
    if kind in pages._IMPORT_BLUEPRINTED:
        obj = form.save(commit=False)
        values, wrong = pages._import_values(obj, cells)
        if wrong:
            raise Refused(*wrong)
        pages._save_edit(request, obj, form, values)
    elif kind == "maintenance":
        pages._save_maintenance(request, obj, form, before)
    else:
        form.save()
        pages._report_edit(request, obj, form)


def _edit(request, model, pk):
    obj = _owned(model, pk)
    fields = (obj.blueprint.custom_fields or []) if model in ("item", "assembly") else []
    columns = pages._import_columns(_kind(obj), fields, obj=obj)
    _save(request, obj, columns, _cells(_body(request), columns, fields))
    return _shown(request, model, pk)


_DELETES = {
    "item": pages.item_delete, "itemblueprint": pages.item_blueprint_delete, "assembly": pages.assembly_delete,
    "assemblyblueprint": pages.assembly_blueprint_delete, "invoice": pages.invoice_delete,
    "maintenance": pages.maintenance_delete, "category": pages.category_delete, "partner": pages.partner_delete,
    "location": pages.location_delete,
}


# contents=true is an assembly's "With contents": its items go, or come back, with it.
def _with_contents(request):
    return {"mode": "tree"} if request.GET.get("contents") == "true" else {}


def _need_delete(request, area):
    if not request.user.can_delete(area):
        raise Refused((None, perms.needs(perms.Level.DELETE, area)), status=403)


def _delete(request, model, pk):
    _owned(model, pk)
    contents = _with_contents(request)
    if contents:
        _need_delete(request, "items")
    _press(request, _DELETES[model], contents, pk=pk)
    return HttpResponse(status=204)


# An admin's, which the route checks; the token may still allow less than its admin may do.
def _restore(request, model, pk):
    contents = _with_contents(request)
    _need_delete(request, perms.AREA_BY_MODEL[model])
    if contents:
        _need_delete(request, "items")
    _press(request, pages.trash_restore, {"sel": f"{model}:{pk}", **contents})
    return _shown(request, model, pk)


# Adds a number to a lot, or takes a negative one off it.
def _adjust(request, model, pk):
    _owned(model, pk)
    amount = _clean(forms.DecimalField(max_digits=12, decimal_places=3), "amount",
                    _entry(_body(request), ("amount",)).get("amount"))
    _press(request, pages.item_adjust, {"action": "remove" if amount < 0 else "add", "amount": str(abs(amount))}, pk=pk)
    return _shown(request, model, pk)


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------

# One row of an import part. The address names its owner, so that column is filled in here.
def _part(obj, what, own, data, row):
    kind = obj._meta.model_name
    columns = pages._import_columns(kind, what=what)
    cells = _cells(data, [c for c in columns if c["name"] != own])
    wrong = row(kind, {**cells, own: entity_label(obj)}, columns)
    if wrong:
        raise Refused(*[(None if name == own else name, message) for name, message in wrong])


def _amount(text):
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _suppliers(request, model, pk):
    options = get_object_or_404(ItemBlueprint, pk=pk).supplier_options
    return _answer([{
        "supplier_name": o.supplier.name, "lead_time_days": o.lead_time_days, "supplier_code": o.supplier_code or None,
        "prices": [{"min_qty": t.min_qty, "unit_price": t.unit_price} for t in o.price_tiers.all()],
    } for o in options.select_related("supplier").prefetch_related("price_tiers")])


# The whole tab, the preferred supplier first. A row it already had keeps its id, so it is changed, not replaced.
def _put_suppliers(request, model, pk):
    obj = _owned(model, pk)
    had = {o.supplier_id: o for o in obj.supplier_options.prefetch_related("price_tiers")}
    rows = []
    for i, entry in enumerate(_body(request, list)):
        at = f"[{i}]"
        prices = _inner_list(entry, "prices", at)
        cells = _entry(entry, ("supplier_name", "lead_time_days", "supplier_code"), at)
        partner = Partner.objects.filter(name__iexact=cells.get("supplier_name", "")).first()
        if partner is None:
            raise Refused((f"{at}.supplier_name", sentence(Partner, "missing") % {
                "value": cells.get("supplier_name", "")}))
        option = had.get(partner.pk)
        ids = {t.min_qty: t.pk for t in option.price_tiers.all()} if option else {}
        tiers = []
        for j, price in enumerate(prices):
            tier = _entry(price, ("min_qty", "unit_price"), f"{at}.prices[{j}]")
            amount = tier.get("min_qty") or "1"
            tiers.append({"id": ids.get(_amount(amount)), "min_qty": amount, "unit_price": tier.get("unit_price"),
                          "at": f"{at}.prices[{j}]"})

        # The first tier is always at 1, so the one given for it leads, or an unpriced one does.
        tiers.sort(key=lambda t: _amount(t["min_qty"]) != 1)
        if not tiers or _amount(tiers[0]["min_qty"]) != 1:
            tiers.insert(0, {"id": ids.get(Decimal(1)), "min_qty": "1", "unit_price": None, "at": f"{at}.prices"})
        rows.append({"id": option.pk if option else None, "supplier": partner.pk, "tiers": tiers,
                     "lead_time_days": cells.get("lead_time_days"), "supplier_code": cells.get("supplier_code")})
    suppliers, bad = pages._parse_suppliers(json.dumps(rows), obj)
    if bad is not None:
        raise Refused(*[(f"[{i}].{'supplier_name' if name == 'supplier' else name}", message)
                        for i, row in enumerate(bad) for name, message in row["errors"].items()],
                      *[(f"{t['at']}.{name}", message)
                        for row in bad for t in row["tiers"] for name, message in t["errors"].items()])
    pages._save_suppliers(request, obj, suppliers)
    return _suppliers(request, model, pk)


def _fields(request, model, pk=None):
    owner = get_object_or_404(pages.entity_model(model), pk=pk) if pk else FieldSchema.load(model)
    return _answer(getattr(owner, pages._import_schema_attr(owner)) or [])


# The whole tab. A label it already had keeps its key, so the values stay with it.
def _put_fields(request, model, pk=None):
    owner = _owned(model, pk) if pk else FieldSchema.load(model)
    old = getattr(owner, pages._import_schema_attr(owner)) or []
    keys, entries, labels = {f["label"].lower(): f["key"] for f in old}, [], set()
    for i, entry in enumerate(_body(request, list)):
        at = f"[{i}]"
        options = _inner_list(entry, "options", at)
        cells = _entry(entry, ("key", "label", "type", "unique"), at)
        try:
            cells["options"] = _cell(options)
            cells["unique"] = "on" if csv_import.boolean(cells.get("unique", "")) else ""
        except ValueError as e:
            raise Refused((at, e))
        form = CustomFieldForm(cells)
        wrong = [(name, message) for name, found in form.errors.items() for message in found]
        if not wrong:
            new = {**{n: form.cleaned_data[n] for n in ("label", "options", "unique")},
                   "type": form.cleaned_data["type"] or "text"}
            wrong = pages._field_misfits(new)
            if new["label"].lower() in labels:
                wrong.append(("label", _("A field with this label already exists.")))
        if wrong:
            raise Refused(*[(f"{at}.{name}", message) for name, message in wrong])
        labels.add(new["label"].lower())
        key = cells.get("key") if cells.get("key") in keys.values() else keys.get(new["label"].lower(), "")
        entries.append({**new, "key": key})
    fields, error = custom_fields.parse_definitions(json.dumps(entries))
    if error:
        raise Refused((None, error))

    # The page asks before a save that drops values, and a program that left a field out may not have meant to.
    lost = (set(keys.values()) - {f["key"] for f in fields}) | custom_fields.became_date(old, fields)
    if lost and request.GET.get("confirm") != "true":
        rows = (pages._SCHEMA_BLUEPRINTS[model][1].all_objects.filter(blueprint=owner) if pk
                else pages.entity_model(model).all_objects.all())
        n = len(custom_fields.objects_with_values(rows, lost))
        if n:
            raise Refused((None, ngettext(
                "This removes values from %(n)d record. Add ?confirm=true to go on.",
                "This removes values from %(n)d records. Add ?confirm=true to go on.", n) % {"n": n}))
    data = {"custom_fields_json": json.dumps(entries), "confirm_fields": "1"}
    if pk:
        _press(request, pages.blueprint_custom_fields, data, model=model, pk=pk)
    else:
        _press(request, pages.field_schema_edit, data, entity=model)
    return _fields(request, model, pk)


def _contents(request, model, pk, status=200):
    return _answer([{
        "id": m["item"].pk, "name": m["item"].display_name, "item_blueprint_name": m["item"].blueprint.name,
        "kind": m["item"].blueprint.tracking, "quantity": 1 if m["quantity"] is None else m["quantity"],
        "unit": None if m["item"].is_individual else m["item"].blueprint.unit,
    } for m in pages._assembly_members(get_object_or_404(Assembly, pk=pk))], status)


def _add_content(request, model, pk):
    data = {"quantity": 1, **_body(request)}
    _part(_owned(model, pk), "members", "assembly_name", data, pages._member_row)
    return _contents(request, model, pk, 201)


# row is the item's id, a lot's too: what of it the assembly holds goes back to the lot.
def _remove_content(request, model, pk, row):
    assembly = _owned(model, pk)
    pile = assembly.placements.filter(item=row).first()
    refusal, _done = pages._remove_member(assembly, f"placement:{pile.pk}" if pile else f"item:{row}")
    if refusal:
        raise Refused((None, refusal), status=404)
    return HttpResponse(status=204)


def _missing(request, model, pk, status=200):
    return _answer([{
        "item_blueprint_name": m["name"], "quantity": m["short"], "unit": m["unit"] or None, "in_stock": m["available"],
    } for m in pages._missing_materials(get_object_or_404(Assembly, pk=pk))], status)


def _create_missing(request, model, pk):
    _part(_owned(model, pk), "missing", "assembly_name", _body(request), pages._missing_row)
    return _missing(request, model, pk, 201)


def _materials(request, model, pk, status=200):
    lines = get_object_or_404(AssemblyBlueprint, pk=pk).materials.select_related("item_blueprint")
    return _answer([{
        "id": m.pk, "item_blueprint_name": m.target_name, "amount": m.qty,
        "unit": None if m.item_blueprint.is_individual else m.item_blueprint.unit} for m in lines], status)


def _add_material(request, model, pk):
    _part(_owned(model, pk), "materials", "assembly_blueprint_name", _body(request), pages._material_row)
    return _materials(request, model, pk, 201)


def _edit_material(request, model, pk, row):
    get_object_or_404(_owned(model, pk).materials, pk=row)
    amount = _clean(forms.DecimalField(max_digits=12, decimal_places=3), "amount",
                    _entry(_body(request), ("amount",)).get("amount"))
    _press(request, pages.assembly_blueprint_update_material, {"line_id": str(row), "qty": str(amount)}, pk=pk)
    return _materials(request, model, pk)


def _remove_material(request, model, pk, row):
    get_object_or_404(_owned(model, pk).materials, pk=row)
    _press(request, pages.assembly_blueprint_remove_material, {"sel": str(row)}, pk=pk)
    return HttpResponse(status=204)


def _lines(request, model, pk, status=200):
    return _answer([{
        "id": r["line"].pk, "name": r["line"].label, "stock": r["stock"], "quantity": r["line"].qty,
        "unit_price": r["line"].unit_price, "vat_rate": r["line"].vat_rate, "total": r["total"],
    } for r in pages._line_rows(get_object_or_404(Invoice, pk=pk))], status)


# The field that says what is added picks the import's template for it.
_LINE_FIELDS = {"item_blueprint_name": "new", "item_name": "existing", "assembly_name": "assembly",
                "description": "nonstock", "shipping": "vat_shipping", "vat": "vat_shipping"}


def _add_line(request, model, pk):
    data = _body(request)
    found = {template for name, template in _LINE_FIELDS.items() if name in data}
    if len(found) != 1:
        raise Refused((None, _("Fill only one of: %(names)s.") % {"names": ", ".join(_LINE_FIELDS)}))
    template = found.pop()
    if template == "existing" and not _named(Item, data, "item_name").is_individual:
        template = "lot"
    if template == "vat_shipping":
        row = pages._vat_shipping_row
    else:
        def row(kind, cells, columns):
            return pages._line_row(kind, template, None, cells, columns, {"priced": {}})
    _part(_owned(model, pk), template, "invoice_name", data, row)
    return _lines(request, model, pk, 201)


def _edit_line(request, model, pk, row):
    invoice = _owned(model, pk)
    line = next((r for r in pages._line_rows(invoice) if r["line"].pk == row), None)
    if line is None:
        raise Http404
    cells = _entry(_body(request), ("quantity", "unit_price"))
    if "quantity" in cells and not line["qty_editable"]:
        raise Refused(("quantity", _("This field cannot be changed.")))
    posted = {}
    if "quantity" in cells:
        posted["qty"] = str(_clean(forms.DecimalField(max_digits=12, decimal_places=3), "quantity", cells["quantity"]))
    if "unit_price" in cells:
        posted["unit_price"] = str(_clean(forms.DecimalField(min_value=0, max_digits=14, decimal_places=4), "unit_price",
                                          cells["unit_price"]))
    _press(request, pages.invoice_update_line, {"line": str(row), **posted}, pk=pk)
    return _lines(request, model, pk)


def _remove_line(request, model, pk, row):
    get_object_or_404(_owned(model, pk).lines, pk=row)
    _press(request, pages.invoice_remove_line, {"sel": str(row)}, pk=pk)
    return HttpResponse(status=204)


# As Create pending items.
def _create_items(request, model, pk):
    lines = list(_owned(model, pk).lines.filter(pending=True).select_related("blueprint", "location"))
    if not lines:
        raise Refused((None, _("Nothing to create")))
    for line in lines:
        pages._create_stock(line)
    return _lines(request, model, pk, 201)


def _checklist(request, model, pk):
    return _answer(get_object_or_404(Maintenance, pk=pk).checklist or [])


def _put_checklist(request, model, pk):
    _owned(model, pk)
    rows = []
    for i, entry in enumerate(_body(request, list)):
        cells = _entry(entry, ("text", "done"), f"[{i}]")
        text = _clean(forms.CharField(max_length=300), f"[{i}].text", cells.get("text", ""))
        try:
            rows.append({"text": text, "done": csv_import.boolean(cells.get("done", ""))})
        except ValueError as e:
            raise Refused((f"[{i}].done", e))
    _press(request, pages.maintenance_checklist, {"checklist_json": json.dumps(rows)}, pk=pk)
    return _checklist(request, model, pk)


# ---------------------------------------------------------------------------
# Files and pictures
# ---------------------------------------------------------------------------

def _upload(request):
    found = request.FILES.getlist("file")
    if len(found) != 1:
        raise Refused(("file", _("Send one file as multipart/form-data, in a field named file.")))
    return found[0]


def _host(model, pk):
    return get_object_or_404(pages.entity_model(model), pk=pk)


def _stored(table, model, pk):
    return table.objects.filter(entity_type=model, entity_id=_host(model, pk).pk).select_related("created_by")


# table is Attachment for the Files tab, whose rows take a note, and GalleryImage for the Gallery.
def _shelf(table, route, store, delete):
    noted = table is Attachment

    def show(request, model, row):
        address = reverse(f"api_{pages._ROUTE_PREFIX[model]}_{route}", kwargs={"pk": row.entity_id, "row": row.pk})
        return {"id": row.pk, "name": row.original_name, "size": row.size,
                **({"note": row.note or None} if noted else {}),
                "address": request.build_absolute_uri(address),
                "created_on": row.created_at, "created_by": _label(row.created_by)}

    def listed(request, model, pk):
        return _answer([show(request, model, row) for row in _stored(table, model, pk)])

    def add(request, model, pk):
        note = [(request.POST.get("note") or "").strip()] if noted else []
        saved, refused = store(_host(model, pk), [_upload(request)], *note)
        if refused:
            raise Refused(*[("file", message) for message in refused])
        return _answer(show(request, model, saved[0]), 201)

    def download(request, model, pk, row):
        found = get_object_or_404(_stored(table, model, pk), pk=row)
        return media.serve_file(found.file.name, found.original_name, attachment=True)

    def remove(request, model, pk, row):
        get_object_or_404(_stored(table, model, pk), pk=row)
        _press(request, delete, {"sel": str(row)}, model=model, pk=pk)
        return HttpResponse(status=204)

    return _address(GET=listed, POST=add, body=("file", "note") if noted else ("file",)), _address(GET=download, DELETE=remove)


_files, _file = _shelf(Attachment, "file", pages._store_files, pages.entity_files_delete)
_gallery, _image = _shelf(GalleryImage, "image", pages._store_images, pages.entity_gallery_delete)


def _thumbnail(request, model, pk):
    image = _host(model, pk).image
    if not image:
        raise Http404
    return media.serve_file(image.name, os.path.basename(image.name))


def _put_thumbnail(request, model, pk):
    _save(request, _owned(model, pk), [], {}, files=MultiValueDict({"image": [_upload(request)]}))
    return _shown(request, model, pk)


def _drop_thumbnail(request, model, pk):
    _save(request, _owned(model, pk), [], {}, clear=True)
    return HttpResponse(status=204)


# ---------------------------------------------------------------------------
# Addresses
# ---------------------------------------------------------------------------

_LINE_BODY = (*_LINE_FIELDS, "quantity", "unit_price", "warehouse_location_name")
_FIELD_TAB = _address(GET=_fields, PUT=_put_fields, body=("label", "type", "options", "unique"))

# A list's own tabs: the end of the route's name and of its address. perms reads the names: _row, create_items.
_TABS = {
    "item": [("adjust", "adjust/", _address(POST=_adjust, body=("amount",)))],
    "itemblueprint": [
        ("suppliers", "suppliers/", _address(GET=_suppliers, PUT=_put_suppliers, body=(
            "supplier_name", "lead_time_days", "supplier_code", "prices"))),
        ("custom_fields", "custom-fields/", _FIELD_TAB)],
    "assembly": [
        ("items", "items/", _address(GET=_contents, POST=_add_content, body=("item_name", "quantity"))),
        ("item_row", "items/<int:row>/", _address(DELETE=_remove_content)),
        ("missing", "missing/", _address(GET=_missing, POST=_create_missing, body=(
            "item_blueprint_name", "quantity", "warehouse_location_name")))],
    "assemblyblueprint": [
        ("blueprints", "blueprints/", _address(GET=_materials, POST=_add_material, body=(
            "item_blueprint_name", "amount"))),
        ("blueprint_row", "blueprints/<int:row>/", _address(PATCH=_edit_material, DELETE=_remove_material, body=(
            "amount",))),
        ("custom_fields", "custom-fields/", _FIELD_TAB)],
    "invoice": [
        ("lines", "lines/", _address(GET=_lines, POST=_add_line, body=_LINE_BODY)),
        ("line_row", "lines/<int:row>/", _address(PATCH=_edit_line, DELETE=_remove_line, body=(
            "quantity", "unit_price"))),
        ("create_items", "create-items/", _address(POST=_create_items))],
    "maintenance": [("checklist", "checklist/", _address(GET=_checklist, PUT=_put_checklist, body=("text", "done")))],
}

_RECORDS, _ONE = _address(GET=_list, POST=_create), _address(GET=_record, PATCH=_edit, DELETE=_delete)
_BACK = _address(POST=_restore)
_PICTURE = _address(GET=_thumbnail, POST=_put_thumbnail, DELETE=_drop_thumbnail, body=("file",))


# (route name, address, model, view), read by api_urls.py and the index.
def _addresses(path, model, name):
    found = [("list", "", _RECORDS)]
    if model in pages._SCHEMA_ENTITIES:
        found.append(("custom_fields", "custom-fields/", _FIELD_TAB))
    found += [(key, "<int:pk>/" + rest, view) for key, rest, view in [
        ("record", "", _ONE), ("restore", "restore/", _BACK), ("thumbnail", "thumbnail/", _PICTURE),
        ("files", "files/", _files), ("file", "files/<int:row>/", _file),
        ("gallery", "gallery/", _gallery), ("image", "gallery/<int:row>/", _image), *_TABS.get(model, [])]]
    return [(f"api_{name}_{key}", f"{path}/{rest}", model, view) for key, rest, view in found]


ADDRESSES = [address for page in LISTS for address in _addresses(*page)]


# ---------------------------------------------------------------------------
# Index
# ---------------------------------------------------------------------------

def _told(columns):
    return [{"name": c["name"], "required": c["required"],
             "note": c["hint"].replace(dates.current(), "YYYY-MM-DD") or None} for c in columns]


# An item's fields differ by kind, and an assembly takes a status only once it exists.
def _describe(model):
    if model == "item":
        return {kind: _told(pages._import_columns(kind)) for kind in ItemBlueprint.Tracking.values}
    if model == "itemblueprint":
        kind = {"name": "kind", "required": True, "note": "/".join(ItemBlueprint.Tracking.values)}
        return [kind, *_told(pages._import_columns("lot_blueprints"))]
    told = _told(pages._import_columns(model))
    if model == "assembly":
        told.append({"name": "status", "required": False, "note": "PATCH: " + "/".join(Assembly.Status.values)})
    return told


# Everything a program needs to start: what this user may open, each address with its methods, and the fields.
def _index(request):
    root = request.build_absolute_uri(reverse("api"))
    lists = {}
    for path, model, _name in LISTS:
        level = request.user.level(perms.AREA_BY_MODEL[model])
        if level < perms.Level.VIEW:
            continue
        lists[path] = {
            "permission": level.name.lower(),
            "query": ["q", "page", "size", *(["deleted"] if request.user.is_superuser else []), *_filters(model)],
            "fields": _describe(model),
            "addresses": [{
                "address": root + route.replace("<int:pk>", "{id}").replace("<int:row>", "{row}"),
                "methods": list(view.methods), **({"body": list(view.body)} if view.body else {}),
            } for _route, route, owner, view in ADDRESSES if owner == model],
        }
    return _answer({"version": settings.APP_VERSION, "docs": DOCS_URL + "api/", "user": request.user.email,
                    "admin": request.user.is_superuser, "lists": lists})


index = _address(GET=_index)
