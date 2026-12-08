# ---------------------------------------------------------------------------
# Every inventory page, in one large module navigated by its region banners.
# The first regions are not an entity: pagination and search, then the entity-page machinery.
# After them comes one region per entity, holding its list, detail tabs, forms and actions.
# ---------------------------------------------------------------------------
import datetime
import json
import os
import uuid
import zipfile
from collections import Counter, defaultdict, namedtuple
from decimal import Decimal, InvalidOperation
from functools import wraps
from urllib.parse import urlencode, urlsplit

from django import forms
from django.apps import apps
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, connection, transaction
from django.forms import BooleanField, NullBooleanField
from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.defaultfilters import filesizeformat
from django.template.loader import render_to_string
from django.urls import resolve, reverse
from django.utils.functional import SimpleLazyObject
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.utils.text import capfirst, format_lazy, slugify
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, gettext_noop, ngettext
from django.views.decorators.http import require_POST

from django.contrib.auth import get_user_model, logout
from django.core.paginator import Paginator
from django.db.models import (
    Case,
    Count,
    DecimalField,
    Exists,
    F,
    Func,
    IntegerField,
    Max,
    OuterRef,
    Prefetch,
    Q,
    QuerySet,
    Subquery,
    Sum,
    TextField,
    Value,
    When,
    prefetch_related_objects,
)
from django.db.models.functions import Cast, Coalesce, NullIf, Trunc
from django.db.models.lookups import Exact
from django.utils import timezone

from core import alerts
from core import attachments as attach
from core import choices
from core import backups
from core import cleanup
from core import csv_import
from core import custom_fields
from core import dates
from core import export
from core import gallery
from core import images as custom_images
from core import mail
from core import media
from core import updates
from core.activity import entity_label, log_activity, render_activity, source
from core.http import referer, same_origin
from core.middleware import get_current_user
from core.models import (DEFAULT_THUMBNAIL_LISTS, ActivityLog, Attachment, DefaultThumbnail, FieldSchema,
                         GalleryImage, SystemSettings, round_price)
from core.templatetags.formatting import currency, day, money, plain_money, plain_qty, price, qty, stamp
from core.toasts import fail, ok
from accounts import lockout, passwords, perms, two_factor

# The concrete model, not get_user_model(), because _SCHEMA_ENTITIES is built at import time.
from accounts.models import User as AuthUser

Verb = ActivityLog.Verb

from . import columns
from . import geocoding
from . import labels
from .forms import (
    AssemblyForm,
    AssemblyBlueprintForm,
    AssignedBlueprintForm,
    AssignedItemForm,
    BulkThumbnailForm,
    CategoryForm,
    ChecklistEntryForm,
    CustomerForm,
    CustomFieldForm,
    DefaultThumbnailForm,
    InvoiceForm,
    InvoiceItemForm,
    ItemForm,
    ItemBlueprintForm,
    LocationForm,
    MaintenanceForm,
    MissingItemForm,
    PartnerForm,
    PermissionImportForm,
    PriceTierForm,
    SourcingForm,
    SupplierPriceForm,
    UserAccessForm,
    UserAdminForm,
    UserCreateForm,
    UserDisableForm,
    name_refusal,
)
from .models import (
    DECIMAL_UNITS,
    Assembly,
    AssemblyBlueprint,
    BlueprintMaterial,
    Category,
    Customer,
    Invoice,
    InvoiceLine,
    Item,
    ItemPlacement,
    ItemBlueprint,
    Location,
    Maintenance,
    Partner,
    PriceTier,
    BlueprintSupplier,
    GeneratedNameMixin,
    holds_due_date,
    name_owner,
    sentence,
)

# ---------------------------------------------------------------------------
# Filter options
# ---------------------------------------------------------------------------

# A group is named after the column it colours, and its key is that column's pill class (state-<key>).
def _item_state_options(lot):
    if lot:
        amount = _("Quantity")
        empty = Q(quantity=0) | Q(quantity__isnull=True)
        return [
            {"key": "not_empty", "label": _("Not empty"), "group": amount, "q": ~empty},
            {"key": "empty", "label": _("Empty"), "group": amount, "q": empty},
        ]
    member = _("In assembly")
    at = _item_place_q()
    flags = []
    for key, label, not_label in (("faulty", _("Faulty"), _("Not faulty")),
                                  ("reserved", _("Reserved"), _("Not reserved")),
                                  ("retired", _("Retired"), _("Not retired"))):
        flags += [
            {"key": key, "label": label, "group": label, "switch": True, "switch_icon": key, "plain": True,
             "q": Q(**{key: True})},
            {"key": "not_" + key, "label": not_label, "group": label, "switch": True, "switch_icon": key,
             "plain": True, "q": Q(**{key: False})},
        ]

    # Switch groups last, in one run: _status_filter.html regroups by switch and draws them after the rest.
    return _placement_options(at) + _overdue_options() + [
        {"key": "member", "label": _("Yes"), "group": member, "plain": True,
         "q": Q(assembly__isnull=False)},
        {"key": "not_member", "label": _("No"), "group": member, "plain": True,
         "q": Q(assembly__isnull=True)},
    ] + flags


def _placement_options(at):
    group = _("Assigned to")
    return [{"key": "warehouse", "label": _("Warehouse location"), "group": group, "q": at["warehouse"]},
            {"key": "location", "label": _("Other location"), "group": group, "q": at["location"]},
            {"key": "user", "label": _("User"), "group": group, "q": at["user"]}]


# The Assigned to pill's class, read off the hop the cell prints, so pill and filter cannot disagree.
def _place_state(hop):
    if not hop:
        return ""
    if "location" in hop:
        return "warehouse" if hop["location"].warehouse else "location"
    return "user"


# Mirrors models.holds_due_date: a site later marked a warehouse leaves its rows' dates until their next save.
def _overdue_q():
    return Q(due_date__lt=timezone.localdate()) & (
        Q(assigned_user__isnull=False) | Q(assigned_location__warehouse=False))


def _overdue_options():
    group = _("Due date")
    return [{"key": "not_overdue", "label": _("Not overdue"), "group": group,
             "q": Q(due_date__isnull=False) & ~_overdue_q()},
            {"key": "overdue", "label": _("Overdue"), "group": group, "q": _overdue_q()},
            {"key": "no_due_date", "label": _("Not set"), "group": group, "plain": True,
             "q": Q(due_date__isnull=True)}]


# The Due date pill's class, by _overdue_q's rule. Needs assigned_location selected.
def _due_state(obj):
    if obj.due_date is None:
        return ""
    late = obj.due_date < timezone.localdate() and holds_due_date(obj)
    return "overdue" if late else "not_overdue"


# The phone row's tint, by precedence.
def _item_state_key(item, lot):
    loc = item.assigned_location
    if lot:
        return "warehouse" if (loc is not None and loc.warehouse) else ""
    if item.assembly_id:
        return "member"
    if loc is not None:
        return "warehouse" if loc.warehouse else "location"
    if item.assigned_user_id:
        return "user"
    return ""


# The EFFECTIVE placement, as _assigned_hop prints it: a member's is its assembly's.
# Each clause spells out assigned_location__isnull=False, or NULL logic makes exclude() drop rows.
def _item_place_q():
    loose, member = Q(assembly__isnull=True), Q(assembly__isnull=False)
    return {
        "warehouse": (loose & Q(assigned_location__isnull=False, assigned_location__warehouse=True))
        | (member & Q(assembly__assigned_location__isnull=False,
                      assembly__assigned_location__warehouse=True)),
        "location": (loose & Q(assigned_location__isnull=False, assigned_location__warehouse=False))
        | (member & Q(assembly__assigned_location__isnull=False,
                      assembly__assigned_location__warehouse=False)),
        "user": (loose & Q(assigned_location__isnull=True, assigned_user__isnull=False))
        | (member & Q(assembly__assigned_location__isnull=True, assembly__assigned_user__isnull=False)),
    }


def _item_list_route(lot):
    return "inventory:lot_item_list" if lot else "inventory:individual_item_list"


def _blueprint_list_route(lot):
    return "inventory:lot_blueprint_list" if lot else "inventory:individual_blueprint_list"


_ITEMS_NAV = {"nav_section": "items"}


# Keys must stay distinct across the two groups: one ticked set holds both.
def _bom_options():
    kind, needed = _("Type"), _("Needed")
    return [
        {"key": "individual", "label": _("Individual item"), "icon": "item", "group": kind},
        {"key": "lot", "label": _("Lot item"), "icon": "lot", "group": kind},
        {"key": "available", "label": _("In stock"), "group": needed},
        {"key": "unavailable", "label": _("Not enough in stock"), "group": needed},
    ]


# Keys must stay distinct across the two groups: one ticked set holds both.
def _member_state_options():
    kind, fit = _("Type"), _("On blueprint")
    return [
        {"key": "individual", "label": _("Individual item"), "icon": "item", "group": kind},
        {"key": "lot", "label": _("Lot item"), "icon": "lot", "group": kind},
        {"key": "on_blueprint", "label": _("Yes"), "group": fit},
        {"key": "off_blueprint", "label": _("No"), "group": fit},
    ]


# The keys are the pill CSS classes themselves, in the Stock column's sort order.
def _line_stock_options():
    stock = _("Stock")
    return [
        {"key": "pending", "label": _("Pending"), "group": stock},
        {"key": "created", "label": _("Created"), "group": stock},
        {"key": "linked", "label": _("Linked"), "group": stock},
        {"key": "other", "label": _("Other"), "group": stock},
    ]


def _member_kind_key(member):
    return "lot" if member["kind"] == "placement" else "individual"


# The keys are the Remaining pill's CSS classes themselves.
def _checklist_state_labels():
    return {
        "in": _("Already added"),
        "ready": _("Ready to add"),
        "short": _("Not enough available"),
    }


# ---------------------------------------------------------------------------
# Show columns
# ---------------------------------------------------------------------------

# Keys must be the table= names given to _column_context, or a table silently stops syncing.
def _table_columns():
    return {
        "category": columns.category(),
        "partner": columns.partner(),
        "location": columns.location(),
        "customer": columns.customer(),
        "item_individual": columns.item(False),
        "item_lot": columns.item(True),
        "blueprint_individual": columns.item_blueprint(False),
        "blueprint_lot": columns.item_blueprint(True),
        "assembly": columns.assembly(),
        "assembly_blueprint": columns.assembly_blueprint(),
        "invoice": columns.invoice(),
        "order_list": columns.order_list(),
        "maintenance": columns.maintenance(),
        "entity_maintenance": columns.maintenance(target=False),
        "location_stock": columns.location_stock(),
        "trash": columns.trash(),
        "user": columns.user(),
        "history": columns.history(),
        "user_history": columns.history(),
        "entity_history": columns.history(subject=False),
    }


# Applies the DIFF, never the whole list: two tables share "created" but not "blueprint".
def _sync_columns(prefs, source, before, after):
    hidden = set(before) - set(after)
    shown = set(after) - set(before)
    if not hidden and not shown:
        return
    for table, cols in _table_columns().items():
        if table == source:
            continue
        keys ={c["key"] for c in cols if not c["fixed"]}
        drop, add = hidden & keys, shown & keys
        if not drop and not add:
            continue
        current = (prefs.get(table) or {}).get("cols")
        if current is None:
            current = [c["key"] for c in cols if c["default"]]
        updated = [k for k in current if k not in drop]
        updated += [k for k in add if k not in updated]
        if updated != current:
            prefs.setdefault(table, {})["cols"] = updated


# An empty answer is real, so test "is None". Stored under the literal "cols", never under param.
def _remembered(request, table, param, valid_keys, defaults=()):
    raw = request.GET.get(param)
    prefs = request.user.table_prefs or {}
    if raw is None:
        saved = (prefs.get(table) or {}).get("cols")
        if saved is None:
            return None
        return [k for k in saved if k in valid_keys]  # a key can vanish when a schema changes
    chosen = [k for k in raw.split(",") if k in valid_keys]
    saved = (prefs.get(table) or {}).get("cols")
    if saved != chosen:
        prefs.setdefault(table, {})["cols"] = chosen
        if request.user.sync_columns:
            _sync_columns(prefs, table,
                          list(saved) if saved is not None else list(defaults), chosen)
        request.user.table_prefs = prefs
        request.user.save(update_fields=["table_prefs", "updated_at"])
    return chosen


# ---------------------------------------------------------------------------
# Remembered filters
# ---------------------------------------------------------------------------

def _filter_slots(request, table):
    return dict(((request.user.table_prefs or {}).get(table) or {}).get("filters") or {})


def _keep_filters(request, table, slots):
    prefs = request.user.table_prefs or {}
    entry = prefs.get(table) or {}
    if (entry.get("filters") or {}) == slots:
        return
    if slots:
        prefs.setdefault(table, {})["filters"] = slots
    else:
        entry.pop("filters")
    request.user.table_prefs = prefs

    # Not updated_at: a filter changes on every search, so Edited would read as the last thing typed.
    request.user.save(update_fields=["table_prefs"])


def _is_bound(param):
    return param.startswith(("dfrom_", "dto_"))


# Call before anything reads the request: the remembered state is written back into request.GET.
def _recall(request, table, search="q", sort=columns.SORT_PARAM, dates=True):
    if not request.user.remember_filters:
        return
    slots = {} if request.GET.get("once") else _filter_slots(request, table)
    get = request.GET.copy()
    for param, slot in ((search, "q"), (sort, "sort")):
        if not param:
            continue
        if param in get:
            value = get[param].strip()
            if value:
                slots[slot] = value
            else:
                slots.pop(slot, None)
        elif slot in slots:
            get[param] = slots[slot]

    # As a group: an unticked bound is a disabled input, which is never sent.
    if dates:
        sent = {k: v.strip() for k, v in get.items() if _is_bound(k)}
        if sent or "dates" in get:
            slots = {k: v for k, v in slots.items() if not _is_bound(k)}
            slots.update({k: v for k, v in sent.items() if v})
        else:
            for k, v in slots.items():
                if _is_bound(k):
                    get[k] = v
    request.GET = get
    _keep_filters(request, table, slots)


def _defaults(options):
    return [o["key"] for o in options if not o.get("off")]


# Run after _recall. Stores only the keys that differ from default, so a new box needs no migration.
def _checked(request, param, valid_keys, default, table=None, stable=None):
    raw = request.GET.get(param)
    default = set(default)
    stable = stable or {}
    memory = table is not None and request.user.remember_filters
    slots = _filter_slots(request, table) if memory else {}
    if raw is not None:
        chosen = set(raw.split(","))
        if memory:
            flipped = [stable.get(k, k) for k in valid_keys if (k in chosen) != (k in default)]
            if flipped:
                slots["states"] = flipped
            else:
                slots.pop("states", None)
            _keep_filters(request, table, slots)
    elif "states" in slots:
        back = {v: k for k, v in stable.items()}
        chosen = default.symmetric_difference(back.get(s, s) for s in slots["states"])
        request.GET = request.GET.copy()
        request.GET[param] = ",".join(k for k in valid_keys if k in chosen)
    else:
        chosen = default
    return [k for k in valid_keys if k in chosen]


# A custom-field box key is only an index into the values in use, so it is remembered by meaning.
def _cf_stable(groups):
    return {o["key"]: "cf:%s=%s" % (g["key"], o["val"])
            for g in groups for o in g["options"] if o["val"] is not None}


# ORed within a group, ANDed across groups; a fully ticked group narrows nothing.
def _narrowing(options, checked):
    groups = {}
    for o in options:
        if o.get("q") is not None:
            groups.setdefault(o.get("group"), []).append(o)
    cond = None
    for opts in groups.values():
        if all(o["key"] in checked for o in opts):
            continue
        clause = Q(pk__in=[])
        for o in opts:
            if o["key"] in checked:
                clause |= o["q"]
        cond = clause if cond is None else (cond & clause)
    return cond


def _only(options, *keys):
    groups = {o.get("group") for o in options if o["key"] in keys}
    return ",".join(o["key"] for o in options
                    if o["key"] in keys or (o.get("group") not in groups and not o.get("off")))


# ---------------------------------------------------------------------------
# Column context
# ---------------------------------------------------------------------------

# "No schema at all", unlike () which means a schema that currently defines nothing.
_NO_SCHEMA = object()


def _column_context(request, builtins, options=_NO_SCHEMA, param="cols", table=None,
                    custom_keys=None, owners=None):
    has_schema = options is not _NO_SCHEMA
    cols = builtins + columns.from_custom(options if has_schema else ())

    # Out of keys too, so removing a field from the panel also drops its tick.
    if custom_keys is not None:
        allowed = set(custom_keys)
        cols = [c for c in cols if not c["custom"] or c["key"] in allowed]
    keys = [c["key"] for c in cols]
    default_keys = [c["key"] for c in cols if c["default"]]
    chosen = _remembered(request, table, param, keys, default_keys) if table else None
    if chosen is None:
        chosen = default_keys

    # Added here, not into chosen, so the stored preference records only what was ticked.
    fixed = {c["key"] for c in cols if c["fixed"]}
    shown_set = set(chosen) | fixed

    # The CSV is read out of the rendered table, so widening shown_set is what exports more columns.
    if export.requested(request) and request.user.export_to_csv == AuthUser.ExportToCsv.ALL:
        shown_set = set(keys)
    shown = [k for k in keys if k in shown_set]  # declared order, not the order they were ticked
    groups = {}
    for c in cols:
        if c["fixed"]:
            continue
        groups.setdefault(c["group"], []).append(
            {"key": c["key"], "label": c["label"], "checked": c["key"] in shown_set,
             **((owners or {}).get(c["key"], {}) if c["custom"] else {})})

    # An empty schema still gets its Custom fields heading.
    if has_schema:
        groups.setdefault(columns.GROUP_CUSTOM, [])
    return {
        "show_columns": True,
        "columns": [c for c in cols if c["key"] in shown_set],
        "all_columns": cols,
        "shown": shown_set,
        "column_groups": [{"label": label, "options": opts,
                           "custom": label == columns.GROUP_CUSTOM} for label, opts in groups.items()],

        # A CSV is safe for column keys, never for custom-field VALUES ("Acme, Inc.").
        "column_tint_keys": ",".join(c["key"] for c in cols if not c["custom"] and not c["fixed"]),
        "column_custom_keys": ",".join(c["key"] for c in cols if c["custom"]),
        "column_initial": {c["key"]: (c["key"] in shown_set) for c in cols if not c["fixed"]},
        "extra_columns": [{"key": c["key"], "label": c["label"]}
                          for c in cols if c["custom"] and c["key"] in shown_set],
        param: ",".join(shown),
    }


def _plain_columns(cols):
    return {"columns": cols, "all_columns": cols, "shown": {c["key"] for c in cols}}


def _cf_picked(request, table, key, vocab, add_param, drop_param):
    prefs = request.user.table_prefs or {}
    stored = (prefs.get(table) or {}).get(key) or []
    picked = [k for k in stored if k in vocab]
    add = request.GET.get(add_param)
    if add in vocab and add not in picked:
        picked.append(add)
    drop = request.GET.get(drop_param)
    if drop is not None:
        picked = [k for k in picked if k != drop]
    if picked != list(stored):
        prefs.setdefault(table, {})[key] = picked
        request.user.table_prefs = prefs
        request.user.save(update_fields=["table_prefs", "updated_at"])
    return picked


# Separate per panel: the panel not clicked in must stay exactly as the user left it.
_CF_COLS_PARAMS = ("cf_add", "cf_drop")
_CF_ROWS_PARAMS = ("cf_add_r", "cf_drop_r")


def _cf_vocab_payload(blueprints, field_labels, filterable):
    if not field_labels:
        return {}
    names, index, fields = [], {}, {}
    for name, schema in blueprints:
        name = str(name or "")
        if name not in index:
            index[name] = len(names)
            names.append(name)
        for f in schema or []:
            key = f.get("key")
            if key in field_labels:
                bp = fields.setdefault(key, {"label": field_labels[key], "bp": []})["bp"]
                if index[name] not in bp:
                    bp.append(index[name])
    for key, f in fields.items():
        more = len(f["bp"]) - 1
        f["of"] = names[f["bp"][0]] + (" +%d" % more if more else "")
        if key not in filterable:
            f["cols_only"] = True
    return {"names": names, "fields": fields}


def _cf_owners(payload):
    names = payload.get("names") or []
    return {k: {"of": f["of"],
                "of_all": ", ".join(names[i] for i in f["bp"]) if len(f["bp"]) > 1 else ""}
            for k, f in (payload.get("fields") or {}).items()}


def _cf_field_context(request, table, blueprints, status, values):
    by_key = {f["key"]: f
              for f in custom_fields.merge_definitions(s for _n, s in blueprints) if f.get("key")}
    vocab = {k: str(f.get("label") or k) for k, f in by_key.items()}

    # Also what drops a stored Filter rows pick whose field has since become text.
    rows_vocab = {k: v for k, v in vocab.items()
                  if by_key[k].get("type") in custom_fields.FILTERABLE}
    cols_keys = _cf_picked(request, table, "cf_cols", vocab, *_CF_COLS_PARAMS)
    rows_keys = _cf_picked(request, table, "cf_rows", rows_vocab, *_CF_ROWS_PARAMS)
    picked = [by_key[k] for k in rows_keys]
    groups = _cf_date_bounds(request, custom_fields.filter_options(
        picked, custom_fields.used_values(values, custom_fields.value_keys(picked))))
    payload = _cf_vocab_payload(blueprints, vocab, rows_vocab)
    owners = _cf_owners(payload)
    for g in groups:
        g.update(owners.get(g["key"], {}))
    keys = [o["key"] for o in status] + [k for g in groups
                                         for k in [g["on_key"]] + [o["key"] for o in g["options"]]]
    checked = set(_checked(request, "states", keys, _defaults(status), table, _cf_stable(groups)))
    return cols_keys, checked, groups, {
        "cf_vocab": payload,
        "cf_filterable": bool(rows_vocab),
        "cf_filters": groups,
        "status_initial": {k: (k in checked) for k in keys},

        # In the panel id, as hx-preserve keeps the FIRST render; find things in a panel by class, not id.
        "cf_cols_sig": "-".join(cols_keys),
        "cf_rows_sig": "-".join(rows_keys),
        "cf_cols_open": any(request.GET.get(p) is not None for p in _CF_COLS_PARAMS),
        "cf_rows_open": any(request.GET.get(p) is not None for p in _CF_ROWS_PARAMS),
    }, owners


# ---------------------------------------------------------------------------
# Sorting and cells
# ---------------------------------------------------------------------------

# Every sortable table must come through here: _th.html 500s on a sortable column with no stamp.
def _sorted(request, qs, ctx, param=columns.SORT_PARAM, python_keys=None,
            default=columns.DEFAULT_SORT, **link):
    valid = columns.sortable_keys(ctx["all_columns"])
    key, direction = columns.parse(request.GET.get(param) or default)
    if key not in valid:
        key, direction = columns.parse(default)

    # Rebuilt from the parsed pair, never the raw param, so a rejected key is not echoed back.
    ctx["sort"] = {"key": key, "dir": direction, "param": param,
                   "value": ("-" if direction == "desc" else "") + key, **link}
    columns.stamp(ctx["all_columns"], key, direction)
    if python_keys and key in python_keys:
        return columns.order_python(list(qs), python_keys[key], direction)
    return columns.order(qs, ctx["all_columns"], key, direction)


# Must match _sort_assigned's order: the location, else the user.
def _place_key(location=None, user=None):
    if location is not None:
        return columns.text_key(location.name)
    return columns.text_key(user.email) if user is not None else None


# schema_for must not query: pass a loaded schema, or a blueprint select_related has fetched.
def _attach_cf_cells(rows, columns, schema_for):
    for row in rows:
        # The item list wraps each row in a dict, keyed "item".
        obj = row["item"] if isinstance(row, dict) else row
        defined = {f.get("key"): f for f in schema_for(obj)}
        cells = []
        for col in columns:
            f = defined.get(col["key"])
            if f is None:
                cells.append({"na": True, "text": ""})
                continue
            val = (obj.field_values or {}).get(col["key"])
            if f.get("type") == "checkbox":
                cells.append({"na": False, "text": _("Yes") if val else _("No"),
                              "csv": "true" if val else "false"})
            elif f.get("type") == "date":
                cells.append({"na": False, "text": day(custom_fields.as_date(val))})
            else:
                cells.append({"na": False, "text": "" if val in (None, "") else str(val)})
        if isinstance(row, dict):
            row["cf_cells"] = cells
        else:
            row.cf_cells = cells


# ---------------------------------------------------------------------------
# Filter rows
# ---------------------------------------------------------------------------

# times are time-of-day groups on a timestamp field, beside the date groups and independent of them.
def _row_filters(request, dates=None, times=None):
    get = request.GET.get
    date_groups = [
        {**_date_bounds(get("dfrom_" + field, ""), get("dto_" + field, ""), field), "label": label}
        for field, label in (dates or [("created_at", _("Created on")), ("updated_at", _("Edited on"))])
    ] + [
        {**_time_bounds(get("dfrom_time_" + field, ""), get("dto_time_" + field, ""), field), "label": label}
        for field, label in (times or [])
    ]
    cond = None
    for g in date_groups:
        if g["condition"] is not None:
            cond = g["condition"] if cond is None else (cond & g["condition"])
    next((g for g in date_groups if g["from"] or g["to"]), date_groups[0])["open"] = True
    return {"dates": date_groups, "condition": cond, "active": cond is not None}


# Items and assemblies only: assigned_at is _with_assigned's annotation.
def _assigned_dates():
    return [("assigned_at", _("Assigned on")), ("created_at", _("Created on")),
            ("updated_at", _("Edited on"))]


# Without the Q object: a stray {{ condition }} would print its repr.
def _filter_ctx(filters):
    return {"dates": filters["dates"]}


# The dfrom_/dto_ prefix makes _recall remember a custom date's bounds with the built-in ones.
def _cf_date_bounds(request, groups):
    for g in groups:
        if not g.get("date"):
            continue
        for end, prefix in (("from", "dfrom_cf_"), ("to", "dto_cf_")):
            day_ = custom_fields.as_date(request.GET.get(prefix + g["key"]))
            g[end], g["param_" + end] = (day_.isoformat() if day_ else ""), prefix + g["key"]
    return groups


def _cf_filter_condition(groups, checked, declared_in=None):
    cond = None
    for g in groups:
        if g["on_key"] not in checked:
            continue
        if g.get("date"):
            # Stored ISO text compares in date order; the regex keeps an empty or stray value out of a bound.
            clause = Q()
            path = "field_values__%s" % g["key"]
            if g["from"] or g["to"]:
                clause &= Q(**{path + "__regex": r"^\d{4}-\d{2}-\d{2}$"})
            if g["from"]:
                clause &= Q(**{path + "__gte": g["from"]})
            if g["to"]:
                clause &= Q(**{path + "__lte": g["to"]})
            if declared_in:
                clause &= Q(**{"%s__contains" % declared_in: [{"key": g["key"]}]})
            cond = clause if cond is None else (cond & clause)
            continue
        clause = Q(pk__in=[])
        for o in g["options"]:
            if o["key"] not in checked:
                continue
            if o["val"] is None:
                # "None" matches both the key absent and the key present but empty.
                clause |= (Q(**{"field_values__%s__isnull" % g["key"]: True})
                           | Q(**{"field_values__%s" % g["key"]: ""}))
            else:
                clause |= Q(**{"field_values__%s" % g["key"]: o["val"]})
        if declared_in:
            # Only rows whose blueprint declares the field, or every other blueprint's rows match "None".
            clause &= Q(**{"%s__contains" % declared_in: [{"key": g["key"]}]})
        cond = clause if cond is None else (cond & clause)
    return cond


def _schema_filters(request, table, schema, values, dates=None, status=None):
    status = status or []
    status_keys = [o["key"] for o in status]
    groups = _cf_date_bounds(request, custom_fields.filter_options(
        schema, custom_fields.used_values(values, custom_fields.value_keys(schema))))
    keys = status_keys +[k for g in groups for k in [g["on_key"]] + [o["key"] for o in g["options"]]]
    checked = set(_checked(request, "states", keys, _defaults(status), table, _cf_stable(groups)))
    status_cond = _narrowing(status, checked)
    cf_cond = _cf_filter_condition(groups, checked)
    filters = _row_filters(request, dates=dates)
    cond = filters["condition"]
    if cf_cond is not None:
        cond = cf_cond if cond is None else (cond & cf_cond)
    ctx = {"dates": filters["dates"],
           "cf_filters": groups,
           "status_initial": {k: (k in checked) for k in keys}}
    return cond, status_cond, ctx


def _date_bounds(raw_from, raw_to, field):
    def parse(raw):
        try:
            return datetime.date.fromisoformat((raw or "").strip())
        except ValueError:
            return None

    lo, hi = parse(raw_from), parse(raw_to)
    stamp = field.endswith("_at")
    cond = None
    if lo is not None:
        cond = Q(**{f"{field}__date__gte" if stamp else f"{field}__gte": lo})
    if hi is not None:
        # __date__lte on a timestamp, never __lte: a bare date is midnight and drops the last day.
        upper = Q(**{f"{field}__date__lte" if stamp else f"{field}__lte": hi})
        cond = upper if cond is None else (cond & upper)
    return {"from": lo.isoformat() if lo else "", "to": hi.isoformat() if hi else "",
            "condition": cond, "field": field,
            "param_from": "dfrom_" + field, "param_to": "dto_" + field}


# A time of day on any date. The upper bound keeps its whole minute: "10:30" still matches 10:30:59.
def _time_bounds(raw_from, raw_to, field):
    def parse(raw):
        try:
            return datetime.time.fromisoformat((raw or "").strip())
        except ValueError:
            return None

    lo, hi = parse(raw_from), parse(raw_to)
    cond = None
    if lo is not None:
        cond = Q(**{f"{field}__time__gte": lo.replace(second=0, microsecond=0)})
    if hi is not None:
        upper = Q(**{f"{field}__time__lte": hi.replace(second=59, microsecond=999999)})
        cond = upper if cond is None else (cond & upper)
    return {"from": lo.strftime("%H:%M") if lo else "", "to": hi.strftime("%H:%M") if hi else "",
            "condition": cond, "field": "time_" + field, "time": True,
            "param_from": "dfrom_time_" + field, "param_to": "dto_time_" + field}


# ---------------------------------------------------------------------------
# Paging
# ---------------------------------------------------------------------------

# Spelled out again in _pager.html; keep the two in step.
PAGE_SIZES = (10, 20, 50, 100, 200, 500, 1000)
DEFAULT_PAGE_SIZE = 10

# The table_prefs key for "same rows per page everywhere": no table is named "*", so it cannot collide.
_SYNC_TABLE = "*"

# Only the selector may send a size: one in a sibling's afterSwap reload would save a stale value.
def _page_size(request, table, param="size"):
    prefs = request.user.table_prefs or {}
    if request.user.sync_page_size:
        table = _SYNC_TABLE
    raw = request.GET.get(param)
    if raw and str(raw).isdigit() and int(raw) in PAGE_SIZES:
        size = int(raw)
        if (prefs.get(table) or {}).get("size") != size:
            prefs.setdefault(table, {})["size"] = size
            request.user.table_prefs = prefs
            request.user.save(update_fields=["table_prefs", "updated_at"])
        return size
    saved = (prefs.get(table) or {}).get("size")
    return saved if saved in PAGE_SIZES else DEFAULT_PAGE_SIZE


# Two tables on one page must never share size_param, or one resizes the other.
def _paginate(request, object_list, table, param="page", size_param="size"):
    return _page(request, object_list, _page_size(request, table, size_param), param)


def _page(request, object_list, size, param):
    if request.GET.get(export.PARAM) == param:
        # len(), not count(): it fills the cache the paginator then reads, so an export stays one query.
        size = max(len(object_list), 1)
    return Paginator(object_list, size).get_page(request.GET.get(param))


# ---------------------------------------------------------------------------
# Info bar
# ---------------------------------------------------------------------------

def _fact(label, value, total=False, options=(), keys=()):
    return {"label": label, "value": value, "total": total,
            "query": {"states": _only(options, *keys)} if keys else None}


def _keys_q(options, keys):
    return _narrowing(options, set(_only(options, *keys).split(",")))


def _keyed_bar(rows, first, options, counted):
    # Case, never filter=: one q matching nothing (an empty pk__in) makes Django report every figure as 0.
    n =rows.aggregate(count=Count("pk"), **{
        "n%d" % i: Count(Case(When(_keys_q(options, keys), then="pk")))
        for i, (keys, _label) in enumerate(counted)})
    return [_fact(first, n["count"]),
            *[_fact(label, n["n%d" % i], options=options, keys=keys)
              for i, (keys, label) in enumerate(counted)]]


# facts must be counted BEFORE the status filter, so a button's figure is what clicking it shows.
def _info_bar(request, facts, total, shown, options=()):
    noun = facts[0]["label"]
    status = [o["key"] for o in options]
    defaults = _defaults(options)
    raw = request.GET.get("states")
    ticked = defaults if raw is None else [k for k in raw.split(",") if k]
    current = {k for k in ticked if k in status}
    kept = [k for k in ticked if k not in status]
    base = {k: v for k, v in request.GET.items()
            if v and (k in ("q", columns.SORT_PARAM) or _is_bound(k))}

    def link(keys):
        params = dict(base, states=",".join(keys)) if set(keys) != set(defaults) else dict(base)
        return "?" + urlencode({**params, **_ONCE})

    default = current == set(defaults) and not kept and not any(k != columns.SORT_PARAM for k in base)
    buttons = [{"label": noun, "value": total, "url": "?" + urlencode(_ONCE), "on": default}]
    plain = []
    for f in facts[1:]:
        if not f["query"]:
            plain.append(f)
            continue
        own = f["query"]["states"].split(",")
        on = current == set(own)
        buttons.append({**f, "on": on, "url": link((defaults if on else own) + kept)})
    return {"buttons": buttons, "facts": plain + [_fact(_("Filtered"), shown)]}


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def _text_search_q(q, fields):
    cond = Q()
    for f in fields:
        cond |= Q(**{f"{f}__icontains": q})
    digits = q.lstrip("#")
    if digits.isdigit():
        cond |= Q(pk=int(digits))
    return cond


# Forward FKs only: a reverse or M2M path multiplies rows.
def _item_search_q(q):
    return _text_search_q(q, [
        "name", "blueprint__name", "blueprint__category__name", "blueprint__manufacturer__name",
        "customer__name", "assigned_location__name", "assigned_user__first_name", "assigned_user__last_name",
        "assigned_user__email", "note", "blueprint__note", "search_text",
        "assembly__name", "assembly__assigned_location__name", "assembly__customer__name",
        "assembly__assigned_user__first_name", "assembly__assigned_user__last_name",
        "assembly__assigned_user__email",
    ])


def _assembly_search_q(q):
    return _text_search_q(q, [
        "name", "blueprint__name", "blueprint__note", "customer__name", "manufacturer__name",
        "assigned_location__name",
        "assigned_user__first_name", "assigned_user__last_name", "assigned_user__email", "note",
        "search_text",
    ])


# ---------------------------------------------------------------------------
# Overview
# ---------------------------------------------------------------------------

# Strip order; the first is where / opens.
_OVERVIEW_TABS = ("summary", "attention", "ongoing", "history")
_CARD_SHOWN = 5
_BACKUP_STALE_DAYS = 7

# The scheduler ticks every minute, so an hour late means it is not running, never merely busy.
_BACKUP_GRACE = datetime.timedelta(hours=1)

# Every web process stamps the scheduler once a minute, so ten silent minutes means none is running.
_SCHEDULER_GRACE = datetime.timedelta(minutes=10)


# In _sidebar.html order, kept in step. Lambdas, so a refused card costs no query.
def _overview_entities(builds, stock):
    ind, lot = ItemBlueprint.Tracking.INDIVIDUAL, ItemBlueprint.Tracking.LOT
    return [
        (_("Individual items"), "inventory:individual_item_list", "icons/lucide/item.html", "items",
         lambda: _item_bar(Item.objects.filter(blueprint__tracking=ind), False)),
        (_("Individual items - Blueprints"), "inventory:individual_blueprint_list",
         "icons/lucide/template.html", "item_blueprints",
         lambda: _item_blueprint_bar(_item_blueprint_rows(ind))),
        (_("Lot items"), "inventory:lot_item_list", "icons/lucide/lot.html", "items",
         lambda: _item_bar(Item.objects.filter(blueprint__tracking=lot), True)),
        (_("Lot items - Blueprints"), "inventory:lot_blueprint_list", "icons/lucide/template.html",
         "item_blueprints", lambda: _item_blueprint_bar(_item_blueprint_rows(lot))),
        (_("Assemblies"), "inventory:assembly_list", "icons/lucide/assembly.html", "assemblies",
         lambda: _assembly_bar(Assembly.objects.all(), builds)),
        (_("Assemblies - Blueprints"), "inventory:assembly_blueprint_list", "icons/lucide/template.html",
         "assembly_blueprints", lambda: _assembly_blueprint_bar(
             _assembly_blueprint_rows(), _assembly_blueprint_options(stock))),
        (_("Order list"), "inventory:order_list", "icons/lucide/order_list.html", "item_blueprints",
         lambda: _order_bar(stock)),
        (_("Invoices"), "inventory:invoice_list", "icons/lucide/invoice.html", "invoices",
         lambda: _invoice_bar(Invoice.objects.annotate(has_file=_invoice_has_file_q()))),
        (_("Maintenance"), "inventory:maintenance_list", "icons/lucide/wrench.html", "maintenance",
         lambda: _maintenance_bar(Maintenance.objects.all())),
        (_("Categories"), "inventory:category_list", "icons/lucide/category.html", "categories",
         lambda: _category_bar(Category.objects.all())),
        (_("Partners"), "inventory:partner_list", "icons/lucide/partner.html", "partners",
         lambda: _partner_bar(Partner.objects.all())),
        (_("Locations"), "inventory:location_list", "icons/lucide/location.html", "locations",
         lambda: _location_bar(Location.objects.all())),
        (_("Customers"), "inventory:customer_list", "icons/lucide/customer.html", "customers",
         lambda: _customer_bar(Customer.objects.all())),
        (_("User management"), "inventory:user_list", "icons/lucide/users.html", None,
         lambda: _user_bar(get_user_model().objects.all(), lockout.locked_out(), passwords.paused())),
        (_("Restore deleted"), "inventory:trash_list", "icons/lucide/restore.html", None,
         lambda: _trash_bar(_trash_count())),
    ]


def _overview_summary(user, builds, stock):
    cards = []
    for label, route, icon, area, bar in _overview_entities(builds, stock):
        if not (user.is_superuser if area is None else user.can_view(area)):
            continue
        facts = []
        for i, f in enumerate(bar()):
            query = {} if i == 0 else f["query"]
            url = reverse(f.get("route", route)) + "?" + urlencode({**query, **_ONCE}) if query is not None else ""
            facts.append({"label": f["label"], "value": f["value"], "url": url})
        cards.append({"label": label, "icon": icon, "facts": facts})
    return cards


def _backup_state():
    cfg = SystemSettings.load()
    rows = backups.listing()
    newest = next((b for b in rows if not b.broken), None)
    due = backups.next_due_at(cfg, backups.last_automatic_at())
    now = timezone.now()
    problems = []
    if newest is None:
        problems.append(_("No backup has been taken yet."))
    elif due is not None and now - due > _BACKUP_GRACE:
        problems.append(_("The automatic backup due %(when)s has not run. Check that the scheduler is "
                          "running.") % {"when": stamp(due)})
    elif due is None and now - newest.created_at > datetime.timedelta(days=_BACKUP_STALE_DAYS):
        age = (now - newest.created_at).days
        problems.append(ngettext("The newest backup is %(n)d day old, and automatic backups are off.",
                                 "The newest backup is %(n)d days old, and automatic backups are off.", age)
                        % {"n": age})
    return {"newest": newest, "due": due, "count": len(rows), "problems": problems}


def _overview_system(backup):
    newest = backup["newest"]
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_database_size(current_database())")
        db_bytes = cursor.fetchone()[0]
    return [
        _fact(_("Version"), settings.APP_VERSION),
        _fact(_("Last backup"), stamp(newest.created_at) if newest else _("None yet")),
        _fact(_("Next backup"), stamp(backup["due"]) if backup["due"] else _("Disabled")),
        _fact(_("Backups kept"), backup["count"]),
        _fact(_("Database size"), filesizeformat(db_bytes)),
    ]


def _ov_card(title, icon, tone, count, rows=(), lines=(), link="", external=False):
    return {"title": title, "icon": icon, "tone": tone, "count": count,
            "rows": list(rows)[:_CARD_SHOWN], "more": max(count - _CARD_SHOWN, 0),
            "lines": list(lines), "link": link, "external": external}


def _ov_row(label, value=""):
    return {"label": label, "value": value}


# Sets a list's whole state. app.js strips it from the address bar, and spells the same literal.
_ONCE = {"once": "1"}


def _ov_link(route, options, *keys):
    return reverse(route) + "?" + urlencode({"states": _only(options, *keys), **_ONCE})


def _ov_backups(backup, title, tone):
    if not backup["problems"]:
        return None
    return _ov_card(title, "icons/lucide/archive.html", tone, len(backup["problems"]), lines=backup["problems"],
                    link=reverse("backups"))


def _ov_scheduler(title, tone):
    last = SystemSettings.load().scheduler_last_tick
    if last is not None and timezone.now() - last <= _SCHEDULER_GRACE:
        return None
    if last is None:
        line = _("The scheduler has never run, so no automatic backup or cleanup has either.")
    else:
        line = _("The scheduler last ran %(when)s, so no automatic backup or cleanup has run since. "
                 "Restart the app to start it again.") % {"when": stamp(last)}
    return _ov_card(title, "icons/lucide/activity.html", tone, 1, lines=[line], link=reverse("backups"))


# Only below_min sorts by fill: an out-of-stock blueprint may watch a min of 0, which fill would divide by.
def _ov_stock(lot, key, title, tone):
    options = _item_blueprint_options()
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    qs = _item_blueprint_rows(tracking).filter(_keys_q(options, [key]))
    if key == "below_min":
        qs = qs.annotate(fill=F("stock") / F("min_stock")).order_by("fill", "name")
    else:
        qs = qs.order_by("name")
    count = qs.count()
    if not count:
        return None
    rows = [_ov_row(bp.name, "%s / %s%s" % (qty(bp.stock), qty(bp.min_stock), " " + bp.unit if lot else ""))
            for bp in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/template.html", tone, count, rows,
                    link=_ov_link("inventory:order_list", _order_options(),
                                  "lot" if lot else "individual", "for_stock", "for_assembly"))


def _ov_low_build(stock, key, title, tone):
    low = sorted(((bp, can) for bp, can in stock.values() if _build_stock_key(bp, can) == key),
                 key=lambda t: t[0].name.lower())
    if key == "below_min":
        low.sort(key=lambda t: t[1] / t[0].min_buildable)  # stable, so names still break ties
    if not low:
        return None
    rows = [_ov_row(bp.name, "%d / %d" % (can, bp.min_buildable)) for bp, can in low]
    return _ov_card(title, "icons/lucide/assembly.html", tone, len(low), rows,
                    link=_ov_link("inventory:assembly_blueprint_list", _assembly_blueprint_options({}), key))


def _ov_builds(builds, key, met, title, tone):
    pks = [pk for pk, b in builds.items() if b.key == key and (b.met or not met)]
    if not pks:
        return None
    qs = Assembly.objects.filter(pk__in=pks).select_related("blueprint").order_by("-updated_at")
    rows = [_ov_row(a.display_name, a.blueprint.name) for a in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/assembly.html", tone, len(pks), rows,
                    link=_ov_link("inventory:assembly_list", _assembly_status_options(), key))


def _ov_items(lot, keys, title, tone):
    options = _item_state_options(lot)
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    qs = (Item.objects.filter(blueprint__tracking=tracking).filter(_keys_q(options, keys))
          .select_related("blueprint", "assigned_user", "assigned_location").order_by("-updated_at"))
    count = qs.count()
    if not count:
        return None
    key = keys[0]
    value = {"user": lambda i: str(i.assigned_user),
             "location": lambda i: i.assigned_location.name}.get(key, lambda i: i.blueprint.name)
    rows = [_ov_row(i.display_name, value(i)) for i in qs[:_CARD_SHOWN]]
    icon = {"faulty": "icons/lucide/faulty.html", "reserved": "icons/lucide/reserved.html",
            "retired": "icons/lucide/retired.html", "user": "icons/lucide/user.html",
            "location": "icons/lucide/location.html"}.get(key, "icons/lucide/lot.html")
    return _ov_card(title, icon, tone, count, rows, link=_ov_link(_item_list_route(lot), options, *keys))


def _ov_blueprints(lot, key, title, tone):
    options = _item_blueprint_options()
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    qs = _item_blueprint_rows(tracking).filter(_keys_q(options, [key]))
    count = qs.count()
    if not count:
        return None
    rows = [_ov_row(bp.name, "%s%s" % (qty(bp.stock), " " + bp.unit if lot else ""))
            for bp in qs.order_by("name")[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/template.html", tone, count, rows,
                    link=_ov_link(_blueprint_list_route(lot), options, key))


def _ov_assemblies_held(title, tone):
    qs = (Assembly.objects.filter(_assembly_place_q()["user"])
          .select_related("assigned_user").order_by("-updated_at"))
    count = qs.count()
    if not count:
        return None
    rows = [_ov_row(a.display_name, str(a.assigned_user)) for a in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/user.html", tone, count, rows,
                    link=_ov_link("inventory:assembly_list", _assembly_status_options(), "user"))


def _ov_overdue(qs, route, options, title, tone):
    qs = (qs.filter(_overdue_q()).select_related("assigned_user", "assigned_location")
          .order_by("due_date", "id"))
    count = qs.count()
    if not count:
        return None
    rows = [_ov_row(o.display_name,
                    o.assigned_user.short_name if o.assigned_user_id else o.assigned_location.name)
            for o in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/history.html", tone, count, rows, link=_ov_link(route, options, "overdue"))


def _ov_maintenance(keys, checklist, title, tone):
    options = _maintenance_status_options()
    qs = (Maintenance.objects.filter(_keys_q(options, keys))
          .select_related("serviced_assembly", "serviced_item").order_by("-updated_at"))
    count = qs.count()
    if not count:
        return None
    if checklist:
        rows = [_ov_row(m.display_name, "%d / %d" % m.progress) for m in qs[:_CARD_SHOWN]]
    else:
        rows = [_ov_row(m.display_name, m.target.display_name if m.target else "") for m in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/checklist.html" if checklist else "icons/lucide/wrench.html", tone, count,
                    rows, link=_ov_link("inventory:maintenance_list", options, *keys))


def _ov_update_card(release, title, tone):
    if not release["newer"]:
        return None
    return _ov_card(title, "icons/lucide/download.html", tone, 1,
                    lines=[_("%(new)s is out. This server runs %(mine)s.")
                           % {"new": release["version"], "mine": settings.APP_VERSION}],
                    link=release["url"] or f"https://github.com/{settings.GITHUB_REPO}/releases",
                    external=True)


# Cache only: before GitHub has been asked, the page fetches this card in a second request.
def _ov_update(title, tone):
    release = updates.cached()
    if release is None:
        return {"pending": True, "tone": tone, "count": 0}
    return _ov_update_card(release, title, tone)


def _ov_invoices(key, value, title, tone):
    options = _invoice_status_options()
    qs = _invoice_base_qs().filter(_keys_q(options, [key])).order_by("date", "id")
    count = qs.count()
    if not count:
        return None
    rows = [_ov_row(inv.display_name, value(inv)) for inv in qs[:_CARD_SHOWN]]
    return _ov_card(title, "icons/lucide/invoice.html", tone, count, rows,
                    link=_ov_link("inventory:invoice_list", options, key))


def _overview_makers(builds, backup, stock):
    P, D = Invoice.Payment, Invoice.Delivery

    def party(inv):
        return inv.party.name

    return {
        "faulty": ("items", _ov_items, (False, _FAULTY_IN_SERVICE)),
        "reserved": ("items", _ov_items, (False, ("reserved",))),
        "retired": ("items", _ov_items, (False, ("retired",))),
        "item_off_site": ("items", _ov_items, (False, ("location", "not_member"))),
        "held_by_users": ("items", _ov_items, (False, ("user", "not_member"))),
        "overdue": ("items", _ov_overdue,
                    (Item.objects.filter(blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL)
                     .select_related("blueprint"), _item_list_route(False), _item_state_options(False))),
        "out_of_stock_individual": ("item_blueprints", _ov_stock, (False, "out_of_stock")),
        "below_min_individual": ("item_blueprints", _ov_stock, (False, "below_min")),
        "no_supplier_individual": ("item_blueprints", _ov_blueprints, (False, "no_supplier")),
        "empty_lots": ("items", _ov_items, (True, ("empty",))),
        "out_of_stock_lot": ("item_blueprints", _ov_stock, (True, "out_of_stock")),
        "below_min_lot": ("item_blueprints", _ov_stock, (True, "below_min")),
        "no_supplier_lot": ("item_blueprints", _ov_blueprints, (True, "no_supplier")),
        "halted": ("assemblies", _ov_builds, (builds, "halted", False)),
        "pending_complete": ("assemblies", _ov_builds, (builds, "in_progress", True)),
        "completed": ("assemblies", _ov_builds, (builds, "completed", False)),
        "in_progress": ("assemblies", _ov_builds, (builds, "in_progress", False)),
        "not_started": ("assemblies", _ov_builds, (builds, "not_started", False)),
        "assembly_held_by_users": ("assemblies", _ov_assemblies_held, ()),
        "assembly_overdue": ("assemblies", _ov_overdue,
                             (Assembly.objects.all(), "inventory:assembly_list", _assembly_status_options())),
        "out_of_stock_build": ("assembly_blueprints", _ov_low_build, (stock, "out_of_stock")),
        "below_min_build": ("assembly_blueprints", _ov_low_build, (stock, "below_min")),
        "unpaid": ("invoices", _ov_invoices, (P.UNPAID, lambda inv: price(inv.sort_total))),
        "no_file": ("invoices", _ov_invoices, ("no_file", party)),
        "in_transit": ("invoices", _ov_invoices, (D.TRANSIT, party)),
        "ready_to_close": ("maintenance", _ov_maintenance, (_READY_TO_CLOSE, True)),
        "closed_open_tasks": ("maintenance", _ov_maintenance, (_CLOSED_OPEN_TASKS, True)),
        "maintenance_in_progress": ("maintenance", _ov_maintenance, (("in_progress",), False)),
        "maintenance_planned": ("maintenance", _ov_maintenance, (("planned",), False)),
        "backups": (None, _ov_backups, (backup,)),
        "scheduler": (None, _ov_scheduler, ()),
        "update": (None, _ov_update, ()),
    }


def _overview_cards(user, builds, backup, stock):
    makers = _overview_makers(builds, backup, stock)
    level = alerts.levels(SystemSettings.load())
    attention, ongoing = [], []
    for key, title, _default in alerts.EVENTS:
        area, build, args = makers[key]
        allowed = backup is not None if area is None else user.can_view(area)
        if level[key] == alerts.NONE or not allowed:
            continue
        card = build(*args, title, level[key])
        if card:
            card["key"] = key
            card["group"] = alerts.GROUP_OF[key]
            (ongoing if level[key] == alerts.INFO else attention).append(card)
    attention.sort(key=lambda c: c["tone"] != alerts.HIGH)
    return attention, ongoing


@login_required
def overview(request):
    user = request.user
    builds = _assembly_states(Assembly.objects.all()) if user.can_view("assemblies") else {}
    backup = _backup_state() if user.is_superuser else None

    # Built on first use and then shared: a summary bar, two cards and the order bar all read it.
    stock = SimpleLazyObject(_build_stock)
    attention, ongoing = _overview_cards(user, builds, backup, stock)
    attention_count = sum(c["count"] for c in attention)
    ongoing_count = sum(c["count"] for c in ongoing)
    ongoing_empty = all(c.get("pending") for c in ongoing)
    for c in attention + ongoing:
        if c.get("pending"):
            info = c["tone"] == alerts.INFO
            empty = ongoing_empty if info else not attention_count
            c["url"] = reverse("overview_update") + "?" + urlencode(
                {"count": ongoing_count if info else attention_count, "clear": int(empty)})
    tab = request.GET.get("tab")

    # History spans every area, so it is an admin's tab.
    if tab == "history" and not user.is_superuser:
        tab = None
    return render(request, "overview.html", {
        "open_tab": tab if tab in _OVERVIEW_TABS else _OVERVIEW_TABS[0],
        "history_loading": (_history_loading(request, reverse("inventory:activity_feed"))
                            if user.is_superuser else ""),
        "attention": attention,
        "attention_count": attention_count,
        "ongoing": ongoing,
        "ongoing_count": ongoing_count,
        "ongoing_empty": ongoing_empty,
        "summary": _overview_summary(user, builds, stock),
        "system": _overview_system(backup) if backup is not None else None,
        "update_check": updates.enabled(),
        **_section("overview"),
    })


@login_required
def overview_version(request):
    return render(request, "_overview_version.html", {"release": updates.latest()})


@login_required
def overview_update(request):
    tone = alerts.levels(SystemSettings.load())["update"]
    card = None
    if request.user.is_superuser and tone != alerts.NONE:
        card = _ov_update_card(updates.latest(), alerts.LABELS["update"], tone)
    if card:
        card["group"] = alerts.GROUP_OF["update"]
    try:
        count = int(request.GET.get("count", 0))
    except ValueError:
        count = 0
    return render(request, "_overview_update.html", {
        "card": card, "clear": request.GET.get("clear") == "1",
        "count": count + (card["count"] if card else 0)})


# ---------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------

_VERB_ICON = {
    Verb.CREATED: "plus",
    Verb.EDITED: "pencil",
    Verb.DELETED: "trash",
    Verb.RESTORED: "restore",
    Verb.ASSIGNED: "move",
    Verb.QR_AUTH: "phone",
    Verb.SIGNED_IN: "login",
    Verb.SIGNED_OUT: "logout",
    Verb.DOWNLOADED: "download",
}


# A function, not a dict: the labels are gettext and must resolve per request.
def _entity_kinds():
    return {
        "item": {"icon": "item", "one": _("Item"), "many": _("Items")},
        "itemblueprint": {"icon": "template", "one": _("Item blueprint"), "many": _("Item blueprints")},
        "assembly": {"icon": "assembly", "one": _("Assembly"), "many": _("Assemblies")},
        "assemblyblueprint": {"icon": "template", "one": _("Assembly blueprint"),
                              "many": _("Assembly blueprints")},
        "category": {"icon": "category", "one": _("Category"), "many": _("Categories")},
        "partner": {"icon": "partner", "one": _("Partner"), "many": _("Partners")},
        "location": {"icon": "location", "one": _("Location"), "many": _("Locations")},
        "customer": {"icon": "customer", "one": _("Customer"), "many": _("Customers")},
        "invoice": {"icon": "invoice", "one": _("Invoice"), "many": _("Invoices")},
        "maintenance": {"icon": "wrench", "one": _("Maintenance"), "many": _("Maintenance")},
        "user": {"icon": "user", "one": _("User"), "many": _("Users")},

        # The backup views log against the settings singleton, since a .jtbak has no row of its own.
        "systemsettings": {"icon": "settings", "one": _("System"), "many": _("System")},
    }


def _kind(kinds, etype):
    key = etype or ""
    return kinds.get(key) or {"icon": "list", "one": key, "many": key}


# Offer every verb: _history_filter measures "fully ticked" against this list.
def _history_options(kinds, types=True, sides=False):
    groups = []
    if sides:
        groups.append((_("Events"), [
            {"key": "side:about", "label": _("Changes to this account"), "icon": "user"},
            {"key": "side:by", "label": _("Actions by this user"), "icon": "history"},
        ]))
    if types:
        groups.append((_("Type"),
                       [{"key": "type:" + k, "label": v["many"], "icon": v["icon"]}
                        for k, v in kinds.items()]))
    groups.append((_("Action"),
                   [{"key": "act:" + v, "label": capfirst(label),
                     "icon": _VERB_ICON.get(v, "list")}
                    for v, label in Verb.choices]))
    return [{**o, "group": label} for label, opts in groups for o in opts]


# A fully ticked group narrows nothing, or an entity_type with no _entity_kinds line silently drops.
def _history_filter(request, kinds, table, types=True, sides=False):
    options = _history_options(kinds, types=types, sides=sides)
    keys = [o["key"] for o in options]
    chosen = _checked(request, "states", keys, keys, table)
    picked_types = [k[len("type:"):] for k in chosen if k.startswith("type:")]
    verbs = [k[len("act:"):] for k in chosen if k.startswith("act:")]
    all_types = [k for k in keys if k.startswith("type:")]
    all_verbs = [k for k in keys if k.startswith("act:")]
    return {
        "context": {
            "status_options": options,
            "status_initial": {k: (k in chosen) for k in keys},
            "states": ",".join(chosen),
        },
        "etypes": picked_types if len(picked_types) < len(all_types) else None,
        "verbs": verbs if len(verbs) < len(all_verbs) else None,
        "sides": ({k[len("side:"):] for k in chosen if k.startswith("side:")} if sides else None),
    }


# One sentence per kind, never the kind glued in: in Slovak its gender changes the verb too.
def _bare_sentences():
    return {
        "item": (_("An item %(name)s was created."), _("An item %(name)s was deleted."),
                 _("An item %(name)s was edited.")),
        "assembly": (_("An assembly %(name)s was created."), _("An assembly %(name)s was deleted."),
                     _("An assembly %(name)s was edited.")),
        "itemblueprint": (_("An item blueprint %(name)s was created."),
                          _("An item blueprint %(name)s was deleted."),
                          _("An item blueprint %(name)s was edited.")),
        "assemblyblueprint": (_("An assembly blueprint %(name)s was created."),
                              _("An assembly blueprint %(name)s was deleted."),
                              _("An assembly blueprint %(name)s was edited.")),
        "category": (_("A category %(name)s was created."), _("A category %(name)s was deleted."),
                     _("A category %(name)s was edited.")),
        "partner": (_("A partner %(name)s was created."), _("A partner %(name)s was deleted."),
                    _("A partner %(name)s was edited.")),
        "location": (_("A location %(name)s was created."), _("A location %(name)s was deleted."),
                     _("A location %(name)s was edited.")),
        "customer": (_("A customer %(name)s was created."), _("A customer %(name)s was deleted."),
                     _("A customer %(name)s was edited.")),
        "invoice": (_("An invoice %(name)s was created."), _("An invoice %(name)s was deleted."),
                    _("An invoice %(name)s was edited.")),
        "maintenance": (_("A maintenance record %(name)s was created."),
                        _("A maintenance record %(name)s was deleted."),
                        _("A maintenance record %(name)s was edited.")),
        "user": (_("A user %(name)s was created."), _("A user %(name)s was deleted."),
                 _("A user %(name)s was edited.")),
    }


_BARE_MESSAGES = ("created", "deleted", "edited")


def _history_description(row, bare):
    sentences = bare.get(row.entity_type)
    if sentences and row.message in _BARE_MESSAGES and not row.params:
        if not row.entity_url:
            return sentences[_BARE_MESSAGES.index(row.message)] % {"name": row.entity_label}
        name = format_html('<a class="ref-link" href="{}">{}</a>', row.entity_url, row.entity_label)
        return format_html(sentences[_BARE_MESSAGES.index(row.message)].replace("%(name)s", "{}"), name)
    return render_activity(row, _history_links(row))


# A name links to its row: the target by its stored label, any other name through params["refs"].
def _history_links(row):
    links = {}
    if row.target_url:
        links.update({k: row.target_url for k, v in (row.params or {}).items() if v == row.target_label})
    links.update({k: url for k, url in row.ref_urls.items() if url})
    return links


# ---------------------------------------------------------------------------
# Entity pages
# ---------------------------------------------------------------------------

_PREVIEW_ROUTE = {
    "item": "inventory:item_preview",
    "assembly": "inventory:assembly_preview",
    "itemblueprint": "inventory:item_blueprint_preview",
    "category": "inventory:category_preview",
    "partner": "inventory:partner_preview",
    "location": "inventory:location_preview",
    "customer": "inventory:customer_preview",
    "assemblyblueprint": "inventory:assembly_blueprint_preview",
    "invoice": "inventory:invoice_preview",
    "maintenance": "inventory:maintenance_preview",
    "user": "inventory:user_preview",
}


# Read by urls.py and _entity_tabs. All three columns differ, so never derive one from another.
ENTITY_PAGES = [
    ("categories", "category", "category"),
    ("partners", "partner", "partner"),
    ("locations", "location", "location"),
    ("customers", "customer", "customer"),
    ("items", "item", "item"),
    ("item-blueprints", "itemblueprint", "item_blueprint"),
    ("assemblies", "assembly", "assembly"),
    ("assembly-blueprints", "assemblyblueprint", "assembly_blueprint"),
    ("invoices", "invoice", "invoice"),
    ("maintenance", "maintenance", "maintenance"),
    ("users", "user", "user"),
]
_ROUTE_PREFIX = {model: name for _path, model, name in ENTITY_PAGES}

_ENTITY_APP = {"user": "accounts"}


def entity_model(etype):
    return apps.get_model(_ENTITY_APP.get(etype, "inventory"), etype)

# Strip order, which _row_actions.html and _assembly_table.html draw their buttons in too.
_EXTRA_TABS = {
    "location": [
        ("stock", gettext_lazy("Stock"), "icons/lucide/stock.html", "inventory:location_stock"),
        ("map", gettext_lazy("Map"), "icons/lucide/map.html", "inventory:location_map"),
    ],
    "itemblueprint": [
        ("suppliers", gettext_lazy("Suppliers & Pricing"), "icons/lucide/partner.html",
         "inventory:item_blueprint_suppliers"),
        ("fields", gettext_lazy("Custom fields"), "icons/lucide/fields.html",
         "inventory:item_blueprint_custom_fields"),
    ],
    "assembly": [
        ("maintenance", gettext_lazy("Maintenance"), "icons/lucide/wrench.html", "inventory:assembly_maintenance"),
        ("items", gettext_lazy("Add items"), "icons/lucide/item_plus.html", "inventory:assembly_items"),
    ],
    "item": [
        ("maintenance", gettext_lazy("Maintenance"), "icons/lucide/wrench.html", "inventory:item_maintenance"),
    ],
    "assemblyblueprint": [
        ("items", gettext_lazy("Add blueprints"), "icons/lucide/template_plus.html",
         "inventory:assembly_blueprint_items"),
        ("bom", gettext_lazy("Available to build"), "icons/lucide/hammer.html", "inventory:assembly_blueprint_bom"),
        ("fields", gettext_lazy("Custom fields"), "icons/lucide/fields.html",
         "inventory:assembly_blueprint_custom_fields"),
    ],
    "invoice": [
        ("lines", gettext_lazy("Add items"), "icons/lucide/item_plus.html", "inventory:invoice_lines"),
    ],
    "maintenance": [
        ("checklist", gettext_lazy("Checklist"), "icons/lucide/checklist.html", "inventory:maintenance_checklist"),
    ],
    "user": [
        ("permissions", gettext_lazy("Permissions"), "icons/lucide/lock.html", "inventory:user_permissions"),
        ("actions", gettext_lazy("Actions"), "icons/lucide/bolt.html", "inventory:user_actions"),
    ],
}


# Mirrors _sidebar.html, whose WORDS must match these.
_SECTIONS = {
    "overview": (gettext_lazy("Overview"), "icons/lucide/overview.html"),
    "items": (gettext_lazy("Items"), "icons/lucide/item.html"),
    "individual": (gettext_lazy("Individual items"), "icons/lucide/item.html"),
    "lot": (gettext_lazy("Lot items"), "icons/lucide/lot.html"),
    "individual_blueprints": (gettext_lazy("Individual items (blueprints)"), "icons/lucide/item.html"),
    "lot_blueprints": (gettext_lazy("Lot items (blueprints)"), "icons/lucide/lot.html"),
    "assembly": (gettext_lazy("Assemblies"), "icons/lucide/assembly.html"),
    "assemblyblueprint": (gettext_lazy("Assemblies (blueprints)"), "icons/lucide/assembly.html"),
    "invoice": (gettext_lazy("Invoices"), "icons/lucide/invoice.html"),
    "maintenance": (gettext_lazy("Maintenance"), "icons/lucide/wrench.html"),
    "category": (gettext_lazy("Categories"), "icons/lucide/category.html"),
    "partner": (gettext_lazy("Partners"), "icons/lucide/partner.html"),
    "location": (gettext_lazy("Locations"), "icons/lucide/location.html"),
    "customer": (gettext_lazy("Customers"), "icons/lucide/customer.html"),
    "user": (gettext_lazy("User management"), "icons/lucide/users.html"),
    "trash": (gettext_lazy("Restore deleted"), "icons/lucide/restore.html"),
}


def _section(key):
    label, icon = _SECTIONS[key]
    return {"section": label, "section_icon": icon}


_LIST_TABS = {
    "items": [
        ("individual", gettext_lazy("Individual items"), "icons/lucide/item.html", "inventory:individual_item_list",
         "items"),
        ("individual_blueprints", gettext_lazy("Individual blueprints"), "icons/lucide/template.html",
         "inventory:individual_blueprint_list", "item_blueprints"),
        ("lot", gettext_lazy("Lot items"), "icons/lucide/lot.html", "inventory:lot_item_list", "items"),
        ("lot_blueprints", gettext_lazy("Lot blueprints"), "icons/lucide/template.html", "inventory:lot_blueprint_list",
         "item_blueprints"),
        ("order", gettext_lazy("Order list"), "icons/lucide/order_list.html", "inventory:order_list", "item_blueprints"),
    ],
    "assembly": [
        ("rows", gettext_lazy("Assemblies"), "icons/lucide/assembly.html", "inventory:assembly_list", "assemblies"),
        ("blueprints", gettext_lazy("Blueprints"), "icons/lucide/template.html", "inventory:assembly_blueprint_list",
         "assembly_blueprints"),
        ("order", gettext_lazy("Order list"), "icons/lucide/order_list.html", "inventory:assembly_order_list",
         "item_blueprints"),
    ],
}


def _list_tabs(request, section, active):
    tabs = []
    for key, label, icon, route, area in _LIST_TABS[section]:
        tabs.append({"key": key, "label": label, "icon": icon, "url": reverse(route),
                     "active": key == active, "count": None,
                     "off": "" if request.user.can_view(area) else perms.needs(perms.Level.VIEW, area),
                     "rule": False})
    return {"tabs": tabs}


# The grey #ID beside a name that does not already carry it.
def _id_note(obj):
    if hasattr(obj, "name_is_generated"):
        return "" if obj.name_is_generated else f"#{obj.pk}"
    return f"#{obj.pk}" if getattr(obj, obj.NAME_FIELD) else ""


def _entity_head(obj):
    model = obj._meta.model_name
    if model == "item":
        lot = not obj.is_individual
        return {"title": obj.name, "subtitle": _id_note(obj), "kind": _("lot item") if lot else _("individual item"),
                "nav": _ITEMS_NAV, **_section("items")}
    if model == "itemblueprint":
        return {"title": obj.name, "subtitle": f"#{obj.id}", "kind": _("blueprint"),
                "nav": _ITEMS_NAV, **_section("items")}
    if model == "assembly":
        return {"title": obj.name, "subtitle": _id_note(obj),
                "nav": None, **_section("assembly")}
    if model == "assemblyblueprint":
        return {"title": obj.name, "subtitle": f"#{obj.id}", "kind": _("blueprint"),
                "nav": None, **_section("assembly")}
    if model in ("invoice", "maintenance"):
        return {"title": obj.display_name, "subtitle": _id_note(obj),
                "nav": None, **_section(model)}
    if model == "user":
        return {"title": obj.email, "subtitle": f"#{obj.id}",
                "nav": None, **_section("user")}
    return {"title": obj.name, "subtitle": f"#{obj.id}",
            "nav": None, **_section(model)}


def _entity_tabs(obj, active):
    model = obj._meta.model_name
    name = _ROUTE_PREFIX[model]
    shared = [
        ("overview", _("Overview"), "icons/lucide/overview.html", _PREVIEW_ROUTE[model]),
        ("edit", _("Edit"), "icons/lucide/pencil.html", f"inventory:{name}_edit"),
        ("history", _("History"), "icons/lucide/history.html", f"inventory:{name}_history"),
        ("gallery", _("Gallery"), "icons/lucide/gallery.html", f"inventory:{name}_gallery"),
        ("files", _("Files"), "icons/lucide/files.html", f"inventory:{name}_files"),
    ]
    extras = _EXTRA_TABS.get(model, [])
    if model == "item" and not obj.is_individual:
        extras = [t for t in extras if t[0] != "maintenance"]
    if model == "location" and not SystemSettings.load().location_maps_enabled:
        extras = [t for t in extras if t[0] != "map"]
    counts = _tab_counts(obj)
    user, area = get_current_user(), perms.area_for(obj)
    edit_off = area is not None and user is not None and not user.can_edit(area)
    maintenance_off = user is not None and not user.can_view("maintenance")
    out = []
    for i, (key, label, icon, route) in enumerate(shared + extras):
        off = ""
        if key == "edit" and edit_off:
            off = perms.needs(perms.Level.EDIT, area)
        elif key == "maintenance" and maintenance_off:
            off = perms.needs(perms.Level.VIEW, "maintenance")
        elif key == "map" and not _mappable(obj):
            off = _("No address or coordinates")
        out.append({
            "key": key, "label": label, "icon": icon,
            "url": reverse(route, args=[obj.pk]), "active": key == active,
            "count": None if off else counts.get(key), "count_id": f"tab-count-{key}",
            "off": off,

            # Not {% ifchanged %}, which fires on the first tab too and would rule off Edit.
            "rule": bool(extras) and i == len(shared),
        })
    return out


# The build counts walk the whole BOM on EVERY tab of the row: about five queries plus one per material.
def _tab_counts(obj):
    et, eid = obj._meta.model_name, obj.pk
    counts = {
        "gallery": GalleryImage.objects.filter(entity_type=et, entity_id=eid).count(),
        "files": Attachment.objects.filter(entity_type=et, entity_id=eid).count(),
    }
    if et in ("itemblueprint", "assemblyblueprint"):
        counts["fields"] = len(obj.custom_fields)
    if et == "itemblueprint":
        counts["suppliers"] = obj.supplier_options.count()
    if et == "assembly":
        _met, done, total = _assembly_build_state(obj)
        counts["items"] = "%d/%d" % (done, total)
    if et == "assemblyblueprint":
        counts["bom"] = _costing_rows(obj, 1)[1]["buildable"]
        counts["items"] = ItemBlueprint.objects.filter(
            pk__in=obj.materials.values_list("item_blueprint_id", flat=True)).count()
    if et == "invoice":
        counts["lines"] = obj.lines.count()
    if et == "maintenance":
        counts["checklist"] = "%d/%d" % obj.progress
    if et == "assembly" or (et == "item" and obj.is_individual):
        counts["maintenance"] = obj.maintenance.count()
    return counts


def _entity_page(obj, active, request=None):
    ctx = {"tabs": _entity_tabs(obj, active), "head": _entity_head(obj)}
    if active == "overview" and request is not None:
        ctx["ops"] = _form_ops(request, obj)
    return ctx


def _form_ops(request, obj):
    model = obj._meta.model_name
    if model == "assembly":
        return {"copy_modal_url": reverse("inventory:assembly_copy", args=[obj.pk]),
                "del_modal_url": reverse("inventory:assembly_delete", args=[obj.pk])}
    if model == "item":
        lot = not obj.is_individual
        ops = {"copy_create_url": reverse(
                   "inventory:lot_item_create" if lot else "inventory:individual_item_create"),
               "copy_id": obj.pk}
        if obj.assembly_id:
            ops["del_off"] = _("Part of an assembly")
        elif obj.placements.all():
            ops["del_off"] = _("Some of it is in an assembly")
        else:
            ops["delete_url"] = reverse("inventory:item_delete", args=[obj.pk])
            ops["del_name"] = obj.display_name
        return ops
    if model in ("itemblueprint", "assemblyblueprint"):
        name = _ROUTE_PREFIX[model]
        ops = {"copy_create_url": reverse(f"inventory:{name}_create"), "copy_id": obj.pk}
        if _blueprint_in_use(obj):
            ops["del_off"] = _("In use")
        else:
            ops["delete_url"] = reverse(f"inventory:{name}_delete", args=[obj.pk])
            ops["del_name"] = obj.name
        return ops
    if model == "user":
        ops = {"copy_create_url": reverse("inventory:user_create"), "copy_id": obj.pk}
        block = _user_block(request.user, obj, "delete")
        if block:
            ops["del_off"] = block
        else:
            ops["del_modal_url"] = reverse("inventory:user_delete", args=[obj.pk])
        return ops
    if model == "invoice":
        return {"copy_create_url": reverse("inventory:invoice_create"), "copy_id": obj.pk,
                "delete_url": reverse("inventory:invoice_delete", args=[obj.pk]),
                "del_name": obj.display_name}
    if model == "maintenance":
        return {"copy_create_url": reverse("inventory:maintenance_create"), "copy_id": obj.pk,
                "delete_url": reverse("inventory:maintenance_delete", args=[obj.pk]),
                "del_name": obj.display_name}
    ops ={"copy_create_url": reverse(f"inventory:{model}_create"), "copy_id": obj.pk}
    if model == "location" and SystemSettings.load().default_item_location_id == obj.pk:
        ops["del_off"] = _("Default location")
    elif _reference_in_use(obj):
        ops["del_off"] = _("In use")
    else:
        ops["delete_url"] = reverse(f"inventory:{model}_delete", args=[obj.pk])
        ops["del_name"] = obj.name
    return ops


# ---------------------------------------------------------------------------
# Links
# ---------------------------------------------------------------------------

def _same_origin(request, key):
    return same_origin(request, request.POST.get(key) or request.GET.get(key) or "")


def _next_url(request):
    return _same_origin(request, "next")


def _preview_url(etype, eid):
    route = _PREVIEW_ROUTE.get(etype or "")
    if route and eid:
        try:
            return reverse(route, args=[eid])
        except Exception:
            return ""
    return ""


# A deleted row gets no link: every preview view uses the default manager, so it would 404.
def _live_previews(pairs):
    wanted = {}
    for etype, eid in pairs:
        if etype and eid and etype in _PREVIEW_ROUTE:
            wanted.setdefault(etype, set()).add(eid)
    live = set()
    for etype, ids in wanted.items():
        # entity_model, never a hardcoded app label: user lives in accounts.
        model = entity_model(etype)
        live |= {(etype, pk) for pk in model.objects.filter(pk__in=ids).values_list("pk", flat=True)}
    return live


def _live_url(etype, eid, live):
    if (etype, eid) not in live:
        return ""
    return _preview_url(etype, eid)


# ---------------------------------------------------------------------------
# Edit reports
# ---------------------------------------------------------------------------

# None, "" and False all mean "not set". The test is "is False", not falsiness, so a real 0 counts.
def _field_value_differs(before, after):
    def blankish(v):
        return v is None or v is False or v == ""

    a = after.pk if hasattr(after, "pk") else after
    b = before.pk if hasattr(before, "pk") else before
    if blankish(a) and blankish(b):
        return False
    return a != b


# Diffs the DB snapshot, never changed_data: the User select always posts, reading as "Changed User".
def _changed_params(form, extra=None, state=None, skip=None):
    snapshot = getattr(form, "_db_snapshot", None)
    if snapshot is None:
        names = list(form.changed_data)
    else:
        names = [
            name for name in form.fields
            if name in snapshot and name in form.cleaned_data
            and _field_value_differs(snapshot[name], form.cleaned_data[name])
        ]
    parts = []
    flags = []
    for name in names:
        if name in (skip or ()):
            continue
        field = form.fields.get(name)
        label = (source(str, field.label) if field and field.label else name.replace("_", " ")).strip()
        if not label:
            continue
        if isinstance(field, BooleanField) and not isinstance(field, NullBooleanField):
            flags.append([label, bool(form.cleaned_data.get(name))])
        else:
            parts.append(label[0].upper() + label[1:])
    params = _bulk_params(parts + list(extra or []), flags, state)
    return params if (params["fields"] or flags or state) else None


# field_values is posted outside the form, so _changed_params cannot see these changes.
def _custom_value_changes(fields, before, after):
    out = []
    for f in fields or []:
        key = f.get("key")
        if key and _field_value_differs((before or {}).get(key), (after or {}).get(key)):
            label = f.get("label") or key
            out.append(label[0].upper() + label[1:])
    return out


# Call unconditionally, never behind form.has_changed(), which the always-posting User select fools.
def _report_edit(request, obj, form, heading=None, *, extra=None, state=None, skip=None):
    before = _form_move(obj, form)
    if before is not None:
        skip = (*(skip or ()), "assigned_location", "assigned_user", "due_date")
    params = _changed_params(form, extra=extra, state=state, skip=skip)
    if params is None and before is None:
        ok(request, _("Nothing changed"))
        return False
    if params is not None:
        log_activity(obj, Verb.EDITED, "edited", **params)
    if before is not None:
        _log_move(obj, before)
    ok(request, heading or _("%(name)s saved") % {"name": entity_label(obj)})
    return True


# ---------------------------------------------------------------------------
# History feed
# ---------------------------------------------------------------------------

# The sentence is worded only when shown, so its stored parameters stand in for it: names, files, fields.
def _history_search_q(q):
    return (
        Q(params_text__icontains=q)
        | Q(message__icontains=q)
        | Q(entity_label__icontains=q)
        | Q(target_label__icontains=q)
        | Q(sort_action__icontains=q)
        | Q(actor__first_name__icontains=q)
        | Q(actor__last_name__icontains=q)
        | Q(actor_email__icontains=q)
        | Q(ts_text__icontains=q)
    )


@login_required
def history_feed(request, etype=None, pk=None):
    if etype is None and not request.user.is_superuser:
        return perms.refuse(request)
    return render(request, "inventory/_history_table.html",
                  _history_context(request, etype, pk, request.path))


# The page's own first paint, until its feed lands: the same controls and headers, no rows.
def _history_loading(request, url, etype=None, pk=None):
    return render_to_string("inventory/_history_table.html",
                            _history_context(request, etype, pk, url, loading=True), request=request)


def _history_context(request, etype, pk, url, loading=False):
    kinds = _entity_kinds()
    is_user = etype == "user" and pk is not None
    table = "user_history" if is_user else ("entity_history" if etype else "history")
    _recall(request, table)
    q = (request.GET.get("q") or "").strip()
    hist = _history_filter(request, kinds, table,
                           types=(etype is None or is_user), sides=is_user)
    filters = _row_filters(request, dates=[("created_at", _("Date"))], times=[("created_at", _("Time"))])

    # Trunc with tzinfo, not a bare cast: created_at is UTC, and the text must match the printed time.
    qs = ActivityLog.objects.annotate(
        ts_text=Cast(Trunc("created_at", "second", tzinfo=timezone.get_current_timezone()),
                     TextField()),
        params_text=Cast("params", TextField()),
        sort_action=Case(*[When(verb=k, then=Value(str(label))) for k, label in Verb.choices],
                         output_field=TextField()),
    )
    if is_user:
        sides = hist["sides"]
        scope = Q(pk__in=[])
        if "about" in sides:
            scope |= Q(entity_type="user", entity_id=pk)
        if "by" in sides:
            scope |= Q(actor_id=pk)
        qs = qs.filter(scope)
    elif etype is not None:
        qs = qs.filter(entity_type=etype)
        if pk is not None:
            qs = qs.filter(entity_id=pk)
    if hist["etypes"] is not None:
        qs = qs.filter(entity_type__in=hist["etypes"])
    if hist["verbs"] is not None:
        qs = qs.filter(verb__in=hist["verbs"])
    if filters["condition"] is not None:
        qs = qs.filter(filters["condition"])
    if q:
        qs = qs.filter(_history_search_q(q))
    if loading:
        qs = qs.none()
    cols = _column_context(request,
                           columns.history(subject=(etype is None or is_user)), table=table)
    qs = _sorted(request, qs, cols, default="-when", base=url, target="#history-region",
                 include="[name=q],[name=states],[name=cols],.sf-history-status .filter-input")
    page_obj = _paginate(request, qs, table)
    bare = _bare_sentences()
    rows = list(page_obj)
    for r in rows:
        refs = (r.params or {}).get("refs") or {}
        r.refs = {k: tuple(v) for k, v in refs.items() if isinstance(v, list) and len(v) == 2}
    live = _live_previews([(r.entity_type, r.entity_id) for r in rows]
                          + [(r.target_type, r.target_id) for r in rows]
                          + [ref for r in rows for ref in r.refs.values()])

    # Security: a user's page is an admin's, as user_link decides for the actor column.
    if not request.user.is_superuser:
        live = {ref for ref in live if ref[0] != "user"}
    for r in rows:
        kind = _kind(kinds, r.entity_type)

        # The settings row's stored label is a fixed English word, not a name, so its kind is shown instead.
        if r.entity_type == "systemsettings":
            r.entity_label = kind["one"]
        r.icon, r.icon_tip = kind["icon"], kind["one"]
        r.verb_icon = _VERB_ICON.get(r.verb, "list")
        r.entity_url = _live_url(r.entity_type, r.entity_id, live)
        r.target_url = _live_url(r.target_type, r.target_id, live)
        r.ref_urls = {k: _live_url(etype, eid, live) for k, (etype, eid) in r.refs.items()}
        r.description = _history_description(r, bare)
    return {"page_obj": page_obj, "q": q, "scoped": etype is not None, "history_url": url,
            "loading": loading, **cols, **hist["context"], **_filter_ctx(filters)}


# ---------------------------------------------------------------------------
# Placement
# ---------------------------------------------------------------------------

def _placement_hop(node):
    if node.assigned_location_id:
        return {"location": node.assigned_location}
    if node.assigned_user_id:
        return {"user": node.assigned_user}
    return None


# A list calling this needs select_related("assembly__assigned_location", "assembly__assigned_user").
def _assigned_hop(obj):
    parent = getattr(obj, "assembly", None) if getattr(obj, "assembly_id", None) else None
    return _placement_hop(parent or obj)


def _in_assembly(obj):
    return obj.assembly if getattr(obj, "assembly_id", None) else None


def _place(obj):
    return obj.assigned_location or obj.assigned_user


def _place_name(place):
    return "" if place is None else entity_label(place)


# Read by the History feed, which links the named row while it is live.
def _ref(obj):
    return [obj._meta.model_name, obj.pk]


def _assigned_params(unit, before, after, due=None):
    params = {"name": unit.display_name, "to": _place_name(after), "refs": {"to": _ref(after)}}
    if before is not None:
        params["from"], params["refs"]["from"] = _place_name(before), _ref(before)
    if due:
        params["day"] = due.isoformat()
    return params


# One event, the same row on everything it names: what moved, the place it left and the place it reached.
def _log_move(obj, before):
    after = _place(obj)
    params = _assigned_params(obj, before, after, obj.due_date)
    for entity in (obj, before, after):
        if entity is not None:
            log_activity(entity, Verb.ASSIGNED, "assigned", target=obj, **params)


# One event on the new row and on its place. A member's place is its assembly, which logs it already.
def _log_created(obj, message="created", **params):
    place = _place(obj) if isinstance(obj, (Item, Assembly)) else None
    if place is None:
        log_activity(obj, Verb.CREATED, message, **params)
        return
    placed = {**_assigned_params(obj, None, place, obj.due_date), "kind": obj._meta.model_name}
    if message == "created":
        log_activity(obj, Verb.CREATED, "created_at", target=obj, **placed)
    else:
        log_activity(obj, Verb.CREATED, message, **params)
    log_activity(place, Verb.CREATED, "created_at", target=obj, **placed)


# The place an edit form's save left, or None when it did not move: is_valid() already wrote the new one.
def _form_move(obj, form):
    snap = getattr(form, "_db_snapshot", None)
    if not isinstance(obj, (Item, Assembly)) or snap is None:
        return None
    loc, user = snap.get("assigned_location"), snap.get("assigned_user")
    if (loc, user) == (obj.assigned_location_id, obj.assigned_user_id) or not (loc or user):
        return None
    if loc:
        return Location.all_objects.filter(pk=loc).first()
    return get_user_model().objects.filter(pk=user).first()


# Must sort exactly as _assigned_hop prints. output_field is mandatory over Char and Email fields.
def _sort_assigned():
    return Coalesce("assigned_location__name", "assigned_user__email",
                    "assembly__assigned_location__name", "assembly__assigned_user__email",
                    output_field=TextField())


_PLACE_FIELDS = {"item": ("assigned_location_id", "assigned_user_id", "assembly_id"),
                 "assembly": ("assigned_location_id", "assigned_user_id")}


# Assigned on/by: the oldest saved version after the newest one placed elsewhere. Coalesce makes NULLs compare.
def _with_assigned(qs):
    cols = _PLACE_FIELDS[qs.model._meta.model_name]
    versions = qs.model.history.model.objects.filter(id=OuterRef("pk"))
    same = [Exact(Coalesce(c, 0), Coalesce(OuterRef(c), 0)) for c in cols]
    placed = Q(*[Q(**{c + "__isnull": False}) for c in cols], _connector=Q.OR)
    first = versions.filter(history_id__gt=Coalesce(OuterRef("placed_after"), 0)).order_by("history_id")
    return qs.alias(
        placed_after=Subquery(versions.exclude(*same).order_by("-history_id").values("history_id")[:1]),
    ).annotate(
        assigned_at=Case(When(placed, then=Subquery(first.values("history_date")[:1]))),
        assigner_id=Case(When(placed, then=Subquery(first.values("history_user_id")[:1]))),
        assigned_by_email=Case(When(placed, then=Subquery(first.values("history_user__email")[:1]))),
    )


# ---------------------------------------------------------------------------
# Entity tabs
# ---------------------------------------------------------------------------

def _entity_subpage(request, model, pk, *, tab, template, extra=None):
    # Access is checked by @entity_guarded on the views: Gallery and Files never come through here.
    obj = get_object_or_404(entity_model(model), pk=pk)
    page = _entity_page(obj, tab)
    return render(request, template, {
        "obj": obj,
        **page,
        **(page["head"]["nav"] or {}),
        **(extra or {}),
    })


def entity_guarded(view):
    def wrapped(request, *args, **kwargs):
        refused = _entity_page_guard(request, kwargs.get("model"))
        if refused:
            return refused
        return view(request, *args, **kwargs)
    wrapped.__name__ = getattr(view, "__name__", "wrapped")
    wrapped.__doc__ = view.__doc__
    return wrapped


# A user row has no area, so this alone keeps an account's photos, files and history to admins.
def _entity_page_guard(request, model):
    if model == "user" and not (request.user.is_active and request.user.is_superuser):
        return perms.refuse(request)
    return None


@login_required
@entity_guarded
def entity_history_page(request, model, pk):
    url = reverse("inventory:entity_history", args=[model, pk])
    return _entity_subpage(
        request, model, pk, tab="history", template="inventory/entity_history.html",
        extra={"history_url": url, "history_loading": _history_loading(request, url, model, pk)})


# ---------------------------------------------------------------------------
# Blueprint tabs
# ---------------------------------------------------------------------------

# _report_edit for a page with no Django form. Never log Verb.EDITED straight from a view instead.
def _report_builder_edit(request, obj, changed, heading):
    if not changed:
        ok(request, _("Nothing changed"))
        return False
    log_activity(obj, Verb.EDITED, "edited", **_bulk_params(changed, []))
    ok(request, heading)
    return True


_SCHEMA_BLUEPRINTS = {
    "itemblueprint": (ItemBlueprint, Item,
                      lambda n: ngettext("Apply to %(n)d item?", "Apply to %(n)d items?", n)),
    "assemblyblueprint": (AssemblyBlueprint, Assembly,
                          lambda n: ngettext("Apply to %(n)d assembly?", "Apply to %(n)d assemblies?", n)),
}


# A field turned into a date keeps only the values that read as one; the save's confirm step counted these rows.
def _clear_non_dates(rows, old, new):
    keys = custom_fields.became_date(old, new)
    if keys:
        custom_fields.clear_non_dates(custom_fields.objects_with_values(rows, keys), keys)


# The SCHEMA only. The VALUES stay in the edit form on purpose: do not split them out too.
@login_required
def blueprint_custom_fields(request, model, pk):
    Model, Owner, ask = _SCHEMA_BLUEPRINTS[model]
    obj = get_object_or_404(Model, pk=pk)
    affected_count = 0
    drops_values = False
    started_dirty = False
    cf_data = obj.custom_fields or []
    if request.method == "POST":
        fields, err = custom_fields.parse_definitions(request.POST.get("custom_fields_json"))
        if err:
            fail(request, err)
            started_dirty = True

            # Re-seed from the RAW posted JSON, so the row that needs fixing survives the re-render.
            try:
                raw = json.loads(request.POST.get("custom_fields_json") or "[]")
                cf_data = raw if isinstance(raw, list) else []
            except (json.JSONDecodeError, TypeError):
                cf_data = []
        else:
            cf_data = fields
            old = obj.custom_fields or []
            changed = (custom_fields.definition_signature(fields)
                       != custom_fields.definition_signature(old))
            removed = {f.get("key") for f in old} - {f["key"] for f in fields}
            n_rows = Owner.objects.filter(blueprint=obj).count() if changed else 0
            if n_rows > 0 and request.POST.get("confirm_fields") != "1":
                affected_count = n_rows
                drops_values = bool(removed or custom_fields.became_date(old, fields))
                started_dirty = True
            else:
                obj.custom_fields = fields
                obj.save()
                # Deleted rows too, or a restore brings the old values back.
                if removed:
                    custom_fields.purge_values(custom_fields.objects_with_values(
                        Owner.all_objects.filter(blueprint=obj), removed), removed)
                _clear_non_dates(Owner.all_objects.filter(blueprint=obj), old, fields)
                _report_builder_edit(
                    request, obj, [gettext_noop("Custom fields")] if changed else [], _("Custom fields saved"))
                return _hx_redirect(request, _next_url(request) or request.path)
    page = _entity_page(obj, "fields")
    return render(request, "inventory/blueprint_custom_fields.html", {
        "obj": obj,
        "custom_fields_data": cf_data,
        "affected_count": affected_count,
        "fields_ask": ask(affected_count) % {"n": affected_count},
        "drops_values": drops_values,
        "started_dirty": started_dirty,
        **page,
        **(page["head"]["nav"] or {}),
    })


@login_required
def item_blueprint_suppliers(request, pk):
    obj = get_object_or_404(ItemBlueprint, pk=pk)
    started_dirty = False
    suppliers_data = _supplier_rows(obj)
    if request.method == "POST":
        suppliers, rows = _parse_suppliers(request.POST.get("suppliers_json"), obj)
        if rows is not None:
            fail(request, _("Check the form"))
            started_dirty = True
            suppliers_data = rows
        elif suppliers is None:
            fail(request, _("Invalid supplier data"))
        else:
            changed = _supplier_signature(obj) != sorted(
                (s["supplier"], s["lead_time_days"], s["supplier_code"],
                 tuple(sorted((t["min_qty"], t["unit_price"]) for t in s["tiers"])))
                for s in suppliers)
            _reconcile_suppliers(obj, suppliers)
            _report_builder_edit(
                request, obj, [gettext_noop("Suppliers & pricing")] if changed else [],
                _("Suppliers & pricing saved"))
            return _hx_redirect(request, _next_url(request) or request.path)
    page = _entity_page(obj, "suppliers")
    return render(request, "inventory/item_blueprint_suppliers.html", {
        "obj": obj,
        "suppliers_data": suppliers_data,
        "all_suppliers": choices.ordered(Partner.objects.filter(role__in=Partner.SUPPLIERS)),
        "started_dirty": started_dirty,
        **page,
        **(page["head"]["nav"] or {}),
    })


# ---------------------------------------------------------------------------
# Gallery
# ---------------------------------------------------------------------------

def _gallery_urls(model, obj):
    name = _ROUTE_PREFIX[model]
    return {
        "gallery_url": reverse(f"inventory:{name}_gallery", args=[obj.pk]),
        "upload_url": reverse(f"inventory:{name}_gallery_upload", args=[obj.pk]),
        "delete_url": reverse(f"inventory:{name}_gallery_delete", args=[obj.pk]),
        "zip_url": reverse(f"inventory:{name}_gallery_zip", args=[obj.pk]),
    }


def _gallery_rows(obj):
    name = _ROUTE_PREFIX[obj._meta.model_name]
    rows = list(GalleryImage.objects.filter(
        entity_type=obj._meta.model_name, entity_id=obj.pk).select_related("created_by"))
    for row in rows:
        row.thumb_url = reverse(f"inventory:{name}_gallery_thumb", args=[obj.pk, row.pk])
        row.full_url = reverse(f"inventory:{name}_gallery_image", args=[obj.pk, row.pk])
        row.download_url = reverse(f"inventory:{name}_gallery_download", args=[obj.pk, row.pk])
    return rows


def _gallery_page(obj):
    images = _gallery_rows(obj)
    return {
        "images": images,
        "gallery_count": len(images),
        **_gallery_urls(obj._meta.model_name, obj),
    }


@login_required
@entity_guarded
def entity_gallery(request, model, pk):
    obj = _files_host(model, pk)
    ctx = _gallery_page(obj)
    if request.htmx:
        return render(request, "inventory/_gallery_grid.html", ctx)
    return render(request, "inventory/entity_gallery.html", {
        "obj": obj,
        **_entity_page(obj, "gallery"),
        **(_entity_head(obj)["nav"] or {}),
        **ctx,
        "max_files": attach.MAX_FILES,
        "max_mb": attach.MAX_FILE_BYTES // (1024 * 1024),
        "drop_rules": gallery.client_rules(),
    })


# readable() is the real guard, not the extension: a fake .png would reach Pillow in save() and 500.
@login_required
@require_POST
@entity_guarded
def entity_gallery_upload(request, model, pk):
    obj = _files_host(model, pk)
    uploads = request.FILES.getlist("files")
    saved, skipped = [], []

    if len(uploads) > attach.MAX_FILES:
        skipped.append(attach.msg_too_many())
        uploads = uploads[:attach.MAX_FILES]

    for f in uploads:
        why = gallery.rejection(f.name, f.size)
        if not why and not custom_images.readable(f):
            why = gallery.msg_not_image(f.name)
        if why:
            skipped.append(why)
            continue
        row = GalleryImage(
            entity_type=obj._meta.model_name, entity_id=obj.pk, original_name=f.name,
            content_type=(f.content_type or "")[:128], size=f.size)
        row.file = f
        row.save()
        saved.append(row)

    if saved:
        log_activity(obj, Verb.EDITED, "gallery_added",
                     name=saved[0].original_name, count=len(saved))
        ok(request, _("%(name)s added") % {"name": saved[0].original_name} if len(saved) == 1
           else ngettext("%(n)d image added", "%(n)d images added", len(saved)) % {"n": len(saved)})
    for why in skipped:
        fail(request, why)
    return render(request, "inventory/_gallery_grid.html", _gallery_page(obj))


@login_required
@require_POST
@entity_guarded
def entity_gallery_delete(request, model, pk):
    obj = _files_host(model, pk)
    ids = [int(v) for v in request.POST.getlist("sel") if v.isdigit()]
    rows = list(GalleryImage.objects.filter(
        entity_type=obj._meta.model_name, entity_id=obj.pk, pk__in=ids))
    for row in rows:
        cleanup.remove_upload(row)
    if rows:
        log_activity(obj, Verb.EDITED, "gallery_removed",
                     name=rows[0].original_name, count=len(rows))
        ok(request, _("%(name)s deleted") % {"name": rows[0].original_name} if len(rows) == 1
           else ngettext("%(n)d image deleted", "%(n)d images deleted", len(rows)) % {"n": len(rows)})
    else:
        fail(request, _("Nothing deleted"))
    return redirect(_gallery_urls(model, obj)["gallery_url"])


# Scoped to the entity, so another row's image id 404s.
def _gallery_row(model, pk, image_id):
    obj = _files_host(model, pk)
    return obj, get_object_or_404(GalleryImage, pk=image_id,
                                  entity_type=obj._meta.model_name, entity_id=obj.pk)


# Inline is safe only because the gallery holds nothing but rasters Pillow decoded.
@login_required
@entity_guarded
def entity_gallery_thumb(request, model, pk, image_id):
    _obj, row = _gallery_row(model, pk, image_id)
    return media.serve_file((row.thumb or row.file).name, row.original_name)


@login_required
@entity_guarded
def entity_gallery_image(request, model, pk, image_id):
    _obj, row = _gallery_row(model, pk, image_id)
    return media.serve_file(row.file.name, row.original_name)


@login_required
@entity_guarded
def entity_gallery_download(request, model, pk, image_id):
    _obj, row = _gallery_row(model, pk, image_id)
    return media.serve_file(row.file.name, row.original_name, attachment=True)


@login_required
@entity_guarded
def entity_gallery_zip(request, model, pk):
    obj = _files_host(model, pk)
    ids = [int(v) for v in request.GET.getlist("sel") if v.isdigit()]
    rows = list(GalleryImage.objects.filter(
        entity_type=obj._meta.model_name, entity_id=obj.pk, pk__in=ids))
    if not rows:
        fail(request, _("Nothing to download"))
        return redirect(_gallery_urls(model, obj)["gallery_url"])
    stem = slugify(_entity_head(obj)["title"]) or obj._meta.model_name
    resp = StreamingHttpResponse(_zip_chunks(rows), content_type="application/zip")
    resp["Content-Disposition"] = f'attachment; filename="{stem}-images.zip"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------

def _files_host(model, pk):
    return get_object_or_404(entity_model(model), pk=pk)


def _files_urls(model, obj):
    name = _ROUTE_PREFIX[model]
    return {
        "files_url": reverse(f"inventory:{name}_files", args=[obj.pk]),
        "upload_url": reverse(f"inventory:{name}_files_upload", args=[obj.pk]),
        "delete_url": reverse(f"inventory:{name}_files_delete", args=[obj.pk]),
        "zip_url": reverse(f"inventory:{name}_files_zip", args=[obj.pk]),
        "download_base": f"inventory:{name}_file_download",
    }


def _files_page(request, obj):
    _recall(request, "files", dates=False)
    q = (request.GET.get("q") or "").strip()
    qs = Attachment.objects.filter(entity_type=obj._meta.model_name, entity_id=obj.pk)
    files_count = qs.count()
    if q:
        qs = qs.filter(_text_search_q(q, [
            "original_name", "note", "created_by__first_name", "created_by__last_name",
            "created_by__email",
        ]))
    urls = _files_urls(obj._meta.model_name, obj)
    cols = _plain_columns(columns.files())
    qs = _sorted(request, qs.select_related("created_by"), cols, default="-uploaded",
                 base=urls["files_url"], target="#files-region", include="[name=q]")
    page_obj = _paginate(request, qs, "files")
    name = _ROUTE_PREFIX[obj._meta.model_name]
    for row in page_obj:
        row.download_url = reverse(f"inventory:{name}_file_download", args=[obj.pk, row.pk])
    return {"page_obj": page_obj, "q": q, "files_count": files_count, **cols, **urls}


@login_required
@entity_guarded
def entity_files(request, model, pk):
    obj = _files_host(model, pk)
    ctx = _files_page(request, obj)
    if request.htmx:
        return render(request, "inventory/_files_table.html", ctx)
    return render(request, "inventory/entity_files.html", {
        "obj": obj,
        **_entity_page(obj, "files"),
        **(_entity_head(obj)["nav"] or {}),
        **ctx,
        "max_files": attach.MAX_FILES,
        "max_mb": attach.MAX_FILE_BYTES // (1024 * 1024),
        "drop_rules": attach.client_rules(),

        # Each pre-rendered into a hidden template: app.js stages rows and cannot include an SVG.
        "icon_stems": sorted(set(attach.ICON_BY_EXT.values()) | {attach.DEFAULT_ICON}),
    })


@login_required
@require_POST
@entity_guarded
def entity_files_upload(request, model, pk):
    obj = _files_host(model, pk)
    note = (request.POST.get("note") or "").strip()
    uploads = request.FILES.getlist("files")
    saved, skipped = [], []

    if len(uploads) > attach.MAX_FILES:
        skipped.append(attach.msg_too_many())
        uploads = uploads[:attach.MAX_FILES]

    for f in uploads:
        why = attach.rejection(f.name, f.size)
        if why:
            skipped.append(why)
            continue
        row = Attachment(
            entity_type=obj._meta.model_name, entity_id=obj.pk, original_name=f.name,
            content_type=(f.content_type or "")[:128], size=f.size, note=note)
        row.file = f
        row.save()
        saved.append(row)

    if saved:
        log_activity(obj, Verb.EDITED, "files_attached",
                     name=saved[0].original_name, count=len(saved))
        ok(request, _("%(name)s uploaded") % {"name": saved[0].original_name} if len(saved) == 1
           else ngettext("%(n)d file uploaded", "%(n)d files uploaded", len(saved)) % {"n": len(saved)})
    for why in skipped:
        fail(request, why)
    if not saved and not skipped:
        fail(request, _("Nothing uploaded"))
    return render(request, "inventory/_files_table.html", _files_page(request, obj))


@login_required
@require_POST
@entity_guarded
def entity_files_delete(request, model, pk):
    obj = _files_host(model, pk)
    ids = [int(v) for v in request.POST.getlist("sel") if v.isdigit()]
    rows = list(Attachment.objects.filter(
        entity_type=obj._meta.model_name, entity_id=obj.pk, pk__in=ids))
    for row in rows:
        cleanup.remove_upload(row)
    if rows:
        log_activity(obj, Verb.EDITED, "files_removed",
                     name=rows[0].original_name, count=len(rows))
        ok(request, _("%(name)s deleted") % {"name": rows[0].original_name} if len(rows) == 1
           else ngettext("%(n)d file deleted", "%(n)d files deleted", len(rows)) % {"n": len(rows)})
    else:
        fail(request, _("Nothing deleted"))
    return redirect(_files_urls(model, obj)["files_url"])


# Always as an attachment: .html and .svg are uploadable, so inline would be stored XSS.
@login_required
@entity_guarded
def entity_file_download(request, model, pk, file_id):
    obj = _files_host(model, pk)
    row = get_object_or_404(Attachment, pk=file_id, entity_type=obj._meta.model_name,
                            entity_id=obj.pk)
    return media.serve_file(row.file.name, row.original_name, attachment=True)


# Non-seekable, so zipfile streams with data descriptors and a ZIP is never held whole.
class _ZipSink:

    def __init__(self):
        self.buf = bytearray()

    def write(self, data):
        self.buf += data
        return len(data)

    def flush(self):
        pass

    def take(self):
        chunk = bytes(self.buf)
        del self.buf[:]
        return chunk


def _zip_chunks(rows, folder_for=None):
    sink = _ZipSink()
    used = {}
    with zipfile.ZipFile(sink, "w", zipfile.ZIP_STORED) as zf:
        for row in rows:
            folder = folder_for(row) if folder_for else ""
            stem, ext = os.path.splitext(row.original_name)
            base = folder + row.original_name
            nth = used.get(base, 0) + 1
            used[base] = nth
            name = base if nth == 1 else f"{folder}{stem} ({nth}){ext}"
            with row.file.open("rb") as src, zf.open(name, "w") as dest:
                while True:
                    chunk = src.read(256 * 1024)
                    if not chunk:
                        break
                    dest.write(chunk)
                    out = sink.take()
                    if out:
                        yield out
            out = sink.take()
            if out:
                yield out
    yield sink.take()


@login_required
@entity_guarded
def entity_files_zip(request, model, pk):
    obj = _files_host(model, pk)
    ids = [int(v) for v in request.GET.getlist("sel") if v.isdigit()]
    rows = list(Attachment.objects.filter(
        entity_type=obj._meta.model_name, entity_id=obj.pk, pk__in=ids))
    if not rows:
        fail(request, _("Nothing to download"))
        return redirect(_files_urls(model, obj)["files_url"])
    stem = slugify(_entity_head(obj)["title"]) or obj._meta.model_name
    resp = StreamingHttpResponse(_zip_chunks(rows), content_type="application/zip")
    resp["Content-Disposition"] = f'attachment; filename="{stem}-files.zip"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------------------
# Overview tab
# A row's own URL: its Edit form's rows, read-only, in the same order, except that Name leads.
# ---------------------------------------------------------------------------

def _rec_text(label, text, **extra):
    return {"label": label, "text": "" if text in (None, "") else str(text), **extra}


# A link only where the viewer could open it; otherwise the same name as plain text. tip names the icon.
def _rec_link(label, obj, icon="", tip=""):
    if obj is None:
        return _rec_text(label, "")
    model = obj._meta.model_name
    user, area = get_current_user(), perms.area_for(obj)
    name = obj.email if model == "user" else getattr(obj, "display_name", None) or obj.name
    if model == "user":
        seen = user is not None and user.is_superuser
    else:
        seen = user is not None and (area is None or user.can_view(area))
    url = reverse(_PREVIEW_ROUTE[model], args=[obj.pk]) if seen and model in _PREVIEW_ROUTE else ""
    return _rec_text(label, name, url=url, icon=icon, tip=tip)


def _rec_note(obj):
    return _rec_text(_("Note"), obj.note, lines=True, note=True)


def _rec_assigned(location=None, user=None):
    label = _("Assigned to")
    if location is not None:
        return {**_rec_link(label, location, "icons/lucide/location.html", _("Location")), "assigned": True}
    if user is not None:
        return {**_rec_link(label, user, "icons/lucide/user.html", _("User")), "assigned": True}
    return {**_rec_text(label, ""), "assigned": True}


def _rec_custom(obj, schema):
    vals = obj.field_values or {}
    rows = []
    for f in schema:
        v = vals.get(f.get("key"))
        if f.get("type") == "checkbox":
            v = _("Yes") if v else _("No")
        elif f.get("type") == "date":
            v = day(custom_fields.as_date(v))
        rows.append(_rec_text(f.get("label") or f.get("key"), v))
    return rows


def _rec_field(bf, inst):
    name, f = bf.name, bf.field
    if name == "note":
        return _rec_note(inst)
    if name == "name" and hasattr(inst, "display_name"):
        return _rec_text(bf.label, inst.display_name)
    on_model = name in {fl.name for fl in inst._meta.concrete_fields}
    raw = getattr(inst, name, None) if on_model else bf.value()
    if isinstance(f, forms.ModelChoiceField):
        return _rec_link(bf.label, raw)
    if isinstance(f, forms.BooleanField):
        return _rec_text(bf.label, _("Yes") if raw else _("No"))
    if name in ("status", "type", "payment", "delivery") and on_model and raw:
        return _rec_text(bf.label, getattr(inst, f"get_{name}_display")(), pill=raw)
    if on_model and raw not in (None, "") and hasattr(inst, f"get_{name}_display"):
        return _rec_text(bf.label, getattr(inst, f"get_{name}_display")())
    if isinstance(f, forms.ChoiceField):
        return _rec_text(bf.label, dict(f.choices).get(raw, raw))
    if isinstance(raw, datetime.date):
        return _rec_text(bf.label, day(raw))
    if isinstance(raw, Decimal):
        return _rec_text(bf.label, plain_qty(raw))
    return _rec_text(bf.label, raw)


def _rec_form_rows(form, skip=()):
    return [_rec_field(bf, form.instance) for bf in form
            if bf.name != "image" and bf.name not in skip and not bf.is_hidden]


def _rec_due(owner, **extra):
    return [_rec_text(_("Due date"), day(owner.due_date), **extra)] if owner.due_date else []


def _rec_assembly(a):
    return [_rec_text(_("Name"), a.name), _rec_link(_("Blueprint"), a.blueprint),
            _rec_link(_("Customer"), a.customer), _rec_link(_("Manufacturer"), a.manufacturer),
            _rec_text(_("Status"), a.get_status_display(), pill=a.status),
            _rec_assigned(a.assigned_location, a.assigned_user), *_rec_due(a), *_rec_sale(a),
            _rec_note(a), *_rec_custom(a, a.blueprint.custom_fields or [])]


def _rec_sale(obj, **extra):
    return [{**_rec_link(_("Sale"), obj.sale_line.invoice), **extra}] if obj.sale_line_id else []


def _rec_item(it):
    rows = [_rec_text(_("Name"), it.name), _rec_link(_("Blueprint"), it.blueprint)]
    held = it.assembly if it.assembly_id else None
    via = _rec_link("", held) if held else None
    if it.is_individual:
        states = [{"icon": f"icons/lucide/{key}.html", "label": lbl}
                  for on, key, lbl in ((it.faulty, "faulty", _("Faulty")), (it.reserved, "reserved", _("Reserved")),
                                       (it.retired, "retired", _("Retired"))) if on]
        rows.append(_rec_text(_("State"), "", states=states))
        rows.append({**_rec_link(_("Customer"), held.customer if held else it.customer), "via": via})
    else:
        rows.append(_rec_text(_("Quantity"), "%s %s" % (qty(it.quantity or Decimal("0")), it.blueprint.unit)))
    owner = held or it
    rows.append({**_rec_assigned(owner.assigned_location, owner.assigned_user), "via": via})
    rows += _rec_due(owner, via=via)
    rows += _rec_sale(held or it, via=via)
    return rows + [_rec_note(it), *_rec_custom(it, it.blueprint.custom_fields or [])]


def _rec_maintenance(m):
    target = m.serviced_assembly or m.serviced_item
    icon, tip = (("icons/lucide/assembly.html", _("Assembly")) if m.serviced_assembly_id
                 else ("icons/lucide/item.html", _("Individual item")))
    rows = [_rec_text(_("Name"), m.display_name),
            _rec_link(_("Serviced"), target, icon, tip),
            _rec_text(_("Status"), m.get_status_display(), pill=m.status)]
    if m.status == Maintenance.Status.DONE:
        rows.append(_rec_text(_("Completed on"), day(m.completed_on) if m.completed_on else ""))
    if m.maintainer == Maintenance.Maintainer.PARTNER:
        rows.append(_rec_link(_("Maintainer"), m.maintainer_partner, "icons/lucide/partner.html", _("Partner")))
    elif m.maintainer == Maintenance.Maintainer.OTHER:
        rows.append(_rec_text(_("Maintainer"), m.maintainer_other))
    else:
        # Text for the phone's record page, links for the Overview tab.
        users = list(m.maintainer_users.all())
        rows.append({**_rec_text(_("Maintainer"), ", ".join(u.email for u in users), icon="icons/lucide/user.html",
                                 tip=_("User")), "links": [_rec_link("", u) for u in users]})
    return rows + [_rec_note(m), *_rec_custom(m, FieldSchema.fields_for(Maintenance))]


_REC_FORMS = {"category": CategoryForm, "partner": PartnerForm, "location": LocationForm,
             "customer": CustomerForm, "invoice": InvoiceForm, "user": UserAdminForm,
             "assemblyblueprint": AssemblyBlueprintForm}


def _rec_meta(obj):
    rows = []
    for field, label in (("created_at", _("Created on")), ("created_by", _("Created by")),
                         ("updated_at", _("Edited on")), ("updated_by", _("Edited by"))):
        if not hasattr(obj, field):
            continue
        val = getattr(obj, field)
        rows.append(_rec_link(label, val) if field.endswith("_by") else _rec_text(label, stamp(val) if val else ""))
    return rows


# Reads _with_assigned's annotations, which _overview adds for items and assemblies.
def _rec_assigned_meta(obj):
    if getattr(obj, "assigned_at", None) is None:
        return []
    who = AuthUser._base_manager.filter(pk=obj.assigner_id).first() if obj.assigner_id else None
    return [_rec_text(_("Assigned on"), stamp(obj.assigned_at)), _rec_link(_("Assigned by"), who)]


def _rec_rows(obj):
    model = obj._meta.model_name
    if model == "assembly":
        rows = _rec_assembly(obj)
    elif model == "item":
        rows = _rec_item(obj)
    elif model == "maintenance":
        rows = _rec_maintenance(obj)
    elif model == "itemblueprint":
        rows = _rec_form_rows(ItemBlueprintForm(instance=obj, tracking=obj.tracking))
    elif model == "invoice":
        rows = _rec_form_rows(InvoiceForm(instance=obj), skip={
            "supplier" if obj.is_sale else "customer", "assign_mode", "assigned_location", "assigned_user"})
        if obj.is_sale:
            at = next((i + 1 for i, r in enumerate(rows) if r["label"] == _("Customer")), len(rows))
            rows.insert(at, {**_rec_assigned(obj.assigned_location, obj.assigned_user), "label": _("Assign to")})
    else:
        rows = _rec_form_rows(_REC_FORMS[model](instance=obj))
    at = next((i for i, r in enumerate(rows) if r.get("note")), len(rows))
    rows[at:at] = _rec_meta(obj)
    at = next((i + 1 for i, r in enumerate(rows) if r.get("assigned")), len(rows))
    rows[at:at] = _rec_assigned_meta(obj)
    if model == "invoice":
        rows += _invoice_total_rows(obj)
    return rows


def _rec_object(model, pk):
    qs = entity_model(model).objects.all()
    if model == "item":
        qs = qs.select_related("blueprint", "assembly__customer", "assembly__assigned_location",
                               "assembly__assigned_user")
    if model in _PLACE_FIELDS:
        qs = _with_assigned(qs)
    return get_object_or_404(qs, pk=pk)


def _overview(request, model, pk):
    obj = _rec_object(model, pk)
    page = _entity_page(obj, "overview", request)
    return render(request, "inventory/entity_overview.html", {
        "obj": obj, "rows": _rec_rows(obj), **page, **(page["head"]["nav"] or {}),
        "label_token": f"{model}:{obj.pk}" if model in LABELABLE else ""})


# _PREVIEW_ROUTE and LABELABLE resolve these names, and printed QR labels point at items/<id>/.
@login_required
def category_preview(request, pk):
    return _overview(request, "category", pk)


@login_required
def partner_preview(request, pk):
    return _overview(request, "partner", pk)


@login_required
def location_preview(request, pk):
    return _overview(request, "location", pk)


@login_required
def customer_preview(request, pk):
    return _overview(request, "customer", pk)


@login_required
def item_blueprint_preview(request, pk):
    return _overview(request, "itemblueprint", pk)


# Outside login_required: a phone opening a printed label from its camera, not a link in this app, goes to /m/.
def _labels_to_phone(route):
    def deco(view):
        @wraps(view)
        def wrapped(request, pk):
            hosts = {request.get_host(), urlsplit(settings.PUBLIC_URL).netloc}
            inside = url_has_allowed_host_and_scheme(request.META.get("HTTP_REFERER", ""), allowed_hosts=hosts)

            # Mobi is in every phone browser's user agent, and in no tablet's or desktop's.
            if "Mobi" in request.META.get("HTTP_USER_AGENT", "") and not inside:
                return redirect(route, pk=pk)
            return view(request, pk)
        return wrapped
    return deco


@_labels_to_phone("phone_item")
@login_required
def item_preview(request, pk):
    return _overview(request, "item", pk)


@_labels_to_phone("phone_assembly")
@login_required
def assembly_preview(request, pk):
    return _overview(request, "assembly", pk)


# ---------------------------------------------------------------------------
# Assembly contents
# ---------------------------------------------------------------------------

def _assembly_contents(a):
    return {
        "assembly": a,
        "items": list(a.items.all()),
        "piles": list(a.placements.all()),
    }


def _content_count(node):
    return len(node["items"]) + len(node["piles"])


def _copy_pile_demand(node, demand=None):
    if demand is None:
        demand = {}
    for p in node["piles"]:
        entry = demand.setdefault(p.item_id, [p.item, Decimal("0")])
        entry[1] += p.quantity
    return demand


# Same row shape as _blueprint_shortfalls: one template renders both.
def _copy_shortfalls(node, times=1):
    short, ids = [], set()
    for item, needed in _copy_pile_demand(node).values():
        total = needed * times
        avail = item.quantity or Decimal("0")
        if total > avail:
            short.append({"name": item.display_name, "needed": total, "available": avail,
                          "unit": item.blueprint.unit})
            ids.add(item.pk)
    return short, ids


# ---------------------------------------------------------------------------
# Building from a blueprint
# ---------------------------------------------------------------------------

def _blueprint_requirements(bp):
    return {
        "blueprint": bp,
        "materials": [
            {
                "blueprint": m.item_blueprint, "qty": m.qty,
                "individual": m.item_blueprint.is_individual,
                "unit": "" if m.item_blueprint.is_individual else m.item_blueprint.unit,
            }
            for m in bp.materials.select_related("item_blueprint")
        ],
    }


def _blueprint_requires_nothing(node):
    return not node["materials"]


# Lot materials only: individual ones are minted fresh, never drawn from stock.
def _blueprint_quantity_demand(node, factor=1, demand=None):
    demand = {} if demand is None else demand
    for m in node["materials"]:
        if not m["individual"]:
            entry = demand.setdefault(m["blueprint"].pk, [m["blueprint"], Decimal("0")])
            entry[1] += m["qty"] * factor
    return demand


def _blueprint_shortfalls(node, times=1):
    short, ids = [], set()
    for bp, needed in _blueprint_quantity_demand(node, times).values():
        avail = _available_stock(bp)
        if needed > avail:
            short.append({"name": bp.name, "needed": needed, "available": avail, "unit": bp.unit})
            ids.add(bp.pk)
    return short, ids


# Stock must be checked by _blueprint_shortfalls first.
def _fill_from_blueprint(assembly, node):
    for m in node["materials"]:
        bp = m["blueprint"]
        if m["individual"]:
            for _i in range(int(m["qty"])):
                it = Item(blueprint=bp, assembly=assembly)
                it.save()
                _log_created(it, "created_for", target=assembly, a=assembly.display_name)
                log_activity(assembly, Verb.EDITED, "component_added", target=it,
                             m=it.display_name)
        else:
            _commit_quantity_from_pool(bp, assembly, m["qty"])


# ---------------------------------------------------------------------------
# Assembly copy and delete
# ---------------------------------------------------------------------------

def _copy_contents_into(src, dest):
    for it in src.items.select_related("blueprint"):
        clone = Item(blueprint=it.blueprint,
                     field_values=custom_fields.without_unique(it.blueprint.custom_fields, it.field_values),
                     reserved=it.reserved, faulty=it.faulty, retired=it.retired, assembly=dest,
                     origin_location=it.origin_location)
        if it.image:
            clone.image = it.image
        clone.save()
        log_activity(clone, Verb.CREATED, "created")
    for p in src.placements.all():
        item = p.item
        item.quantity = (item.quantity or Decimal("0")) - p.quantity
        item.save()
        ItemPlacement(item=item, assembly=dest, quantity=p.quantity).save()
        log_activity(item, Verb.EDITED, "committed_copy", target=dest,
                     q=plain_qty(p.quantity), a=dest.display_name)


def _release_assembly_children(a):
    for it in a.items.all():
        loc = _leave_assembly(it)
        log_activity(it, Verb.EDITED, "returned_to", target=a, loc=loc.name if loc else "",
                     refs={"loc": _ref(loc)} if loc else {})
    for p in a.placements.all():
        p.item.quantity = (p.item.quantity or Decimal("0")) + p.quantity
        p.item.save()
        p.delete()


# Security: the contents are items, so deleting them takes that area's Delete as well.
def _tree_delete_off(user):
    return {"tree_off": perms.why_not(user, [("items",)], perms.Level.DELETE)}


def _delete_assembly(a, with_contents, batch=None):
    a.contents_at_delete = {"items": [it.pk for it in a.items.all()],
                            "piles": [p.pk for p in a.placements.all()]}
    if with_contents:

        # The members share the assembly's batch: they went in one click.
        for it in a.items.all():
            log_activity(it, Verb.DELETED, "deleted")
            it.delete(batch=batch)
        for p in a.placements.all():
            _return_pile_from_assembly(p)
    else:
        _release_assembly_children(a)
    log_activity(a, Verb.DELETED, "deleted")
    a.delete(batch=batch)


# What a restore can put back: members trashed with it, and what it held that still sits unused in a warehouse.
def _returning_contents(a):
    kept = a.contents_at_delete or {}
    items = list(Item.all_objects.select_related("blueprint").filter(
        Q(assembly=a, deleted_at__isnull=False)
        | Q(pk__in=kept.get("items", []), deleted_at__isnull=True, assembly__isnull=True,
            assigned_user__isnull=True, assigned_location__warehouse=True)).order_by("pk"))
    piles = [p for p in ItemPlacement.all_objects.select_related("item", "item__blueprint")
             .filter(pk__in=kept.get("piles", []), item__deleted_at__isnull=True).order_by("pk")
             if (p.item.quantity or Decimal("0")) >= p.quantity]
    return {"assembly": a, "items": items, "piles": piles}


def _bring_back_contents(a):
    node = _returning_contents(a)
    refused = []
    for it in node["items"]:
        if it.deleted_at is None:
            _join_assembly(it, a)
            continue
        block = _restore_block(it)
        if block:
            refused.append(block)
            continue
        _restore_logged(it)
    for p in node["piles"]:
        err = _commit_to_assembly(p.item, a, p.quantity)
        if err:
            refused.append(err)
    return refused


@login_required
def assembly_copy(request, pk):
    a = get_object_or_404(Assembly, pk=pk)
    node = _assembly_contents(a)
    shortfalls, short_ids = _copy_shortfalls(node)
    return render(request, "inventory/_assembly_copy_modal.html",
                  {"assembly": a, "tree": node, "n_items": _content_count(node),
                   "shortfalls": shortfalls, "short_ids": short_ids,
                   "items_off": perms.why_not(request.user, [("items",)], perms.Level.EDIT)})


@login_required
def assembly_delete(request, pk):
    a = get_object_or_404(Assembly, pk=pk)
    if request.method == "POST":
        tree = request.POST.get("mode") == "tree"
        if tree and _tree_delete_off(request.user)["tree_off"]:
            return perms.refuse(request, perms.Level.DELETE)
        _delete_assembly(a, tree, batch=_delete_batch() if tree else None)
        ok(request, _("%(name)s deleted") % {"name": a.display_name})
        return redirect("inventory:assembly_list")
    return render(request, "inventory/_assembly_delete_modal.html",
                  {"assembly": a, "tree": _assembly_contents(a), **_tree_delete_off(request.user)})


# ---------------------------------------------------------------------------
# Copy helpers
# ---------------------------------------------------------------------------

def _copy_name(model, base):
    if not base:
        return base
    word = _("copy")
    candidate = f"{base} ({word})"
    n = 2
    while name_owner(model, candidate):
        candidate = f"{base} ({word} {n})"
        n += 1
    return candidate


# Needed on the POST too: a file input posts nothing, so FileField.clean falls back to this INITIAL.
def _copy_image_initial(src):
    return {"image": src.image} if src is not None and getattr(src, "image", None) else {}


def _duplicate_initial(request, model, fields):
    pk = request.GET.get("copy")
    src = model.objects.filter(pk=pk).first() if pk else None
    if src is None:
        return {}
    if request.method == "POST":
        return _copy_image_initial(src)
    name = getattr(src, model.NAME_FIELD)
    initial = {model.NAME_FIELD: _copy_name(model, name) if name else "",
               **_copy_image_initial(src)}
    for f in fields:
        initial[f] = getattr(src, f)

    # Unique ones too: the form refuses the save until the value is changed.
    values = src.field_values or {}
    for f in FieldSchema.fields_for(model):
        key = f.get("key")
        if key and key in values:
            initial["cf_" + key] = (custom_fields.as_date(values[key]) if f.get("type") == "date"
                                    else values[key])
    return initial


# The cap is the real guard and must match the input's max.
def _batch_count(request, cap=500):
    if request.POST.get("create_multiple") != "on":
        return 1
    try:
        n = int(request.POST.get("create_count") or "1")
    except (TypeError, ValueError):
        n = 1
    return max(1, min(n, cap))


from core.http import hx_redirect as _hx_redirect  # noqa: E402


# ---------------------------------------------------------------------------
# Reference entities in use
# ---------------------------------------------------------------------------

# A soft delete trips no FK constraint, so this is the only in-use rule: the list and the delete read it.
_REFERENCE_USES = {
    "Category": [
        lambda ref: ItemBlueprint.objects.filter(category=ref),
    ],
    "Partner": [
        # A join skips the manager, so soft-deleted sourcing rows are excluded by hand.
        lambda ref: ItemBlueprint.objects.filter(supplier_options__supplier=ref,
                                                 supplier_options__deleted_at__isnull=True),
        lambda ref: Invoice.objects.filter(supplier=ref),
        lambda ref: ItemBlueprint.objects.filter(manufacturer=ref),
        lambda ref: Assembly.objects.filter(manufacturer=ref),
        lambda ref: Maintenance.objects.filter(maintainer_partner=ref),
    ],
    "Location": [
        lambda ref: Item.objects.filter(assigned_location=ref),
        lambda ref: Assembly.objects.filter(assigned_location=ref),
    ],
    "Customer": [
        lambda ref: Item.objects.filter(customer=ref),
        lambda ref: Assembly.objects.filter(customer=ref),
        lambda ref: Invoice.objects.filter(customer=ref),
    ],
}


# Exists per use, never a joined Q: a join multiplies rows and breaks the pager's count.
def _in_use_annotation(model):
    cond = None
    for queryset_for in _REFERENCE_USES[model.__name__]:
        clause = Exists(queryset_for(OuterRef("pk")))
        cond = clause if cond is None else cond | clause
    return cond


def _reference_in_use(obj):
    return any(queryset_for(obj).exists() for queryset_for in _REFERENCE_USES[type(obj).__name__])


def _reject_reference_delete(request, obj, list_route):
    if not _reference_in_use(obj):
        return None
    fail(request, _("In use"))
    return _hx_redirect(request, list_route)


# ---------------------------------------------------------------------------
# Per-type custom-field schemas
# ---------------------------------------------------------------------------

# Keys must also be _SECTIONS keys, which supply the heading.
_SCHEMA_ENTITIES = {
    "category": (Category, "inventory:category_list",
                 lambda n: ngettext("Apply to %(n)d category?", "Apply to %(n)d categories?", n)),
    "partner": (Partner, "inventory:partner_list",
                lambda n: ngettext("Apply to %(n)d partner?", "Apply to %(n)d partners?", n)),
    "location": (Location, "inventory:location_list",
                 lambda n: ngettext("Apply to %(n)d location?", "Apply to %(n)d locations?", n)),
    "customer": (Customer, "inventory:customer_list",
                 lambda n: ngettext("Apply to %(n)d customer?", "Apply to %(n)d customers?", n)),
    "invoice": (Invoice, "inventory:invoice_list",
                lambda n: ngettext("Apply to %(n)d invoice?", "Apply to %(n)d invoices?", n)),
    "maintenance": (Maintenance, "inventory:maintenance_list",
                    lambda n: ngettext("Apply to %(n)d maintenance record?",
                                       "Apply to %(n)d maintenance records?", n)),
    "user": (AuthUser, "inventory:user_list",
             lambda n: ngettext("Apply to %(n)d user?", "Apply to %(n)d users?", n)),
}


@login_required
def field_schema_edit(request, entity):
    if entity not in _SCHEMA_ENTITIES:
        raise Http404
    model, list_route, ask = _SCHEMA_ENTITIES[entity]
    schema = FieldSchema.load(entity)
    affected_count = 0
    drops_values = False
    fields = schema.fields or []

    if request.method == "POST":
        parsed, error = custom_fields.parse_definitions(request.POST.get("custom_fields_json"))
        if error:
            fail(request, error)

            # Re-seed from the RAW posted JSON, so the typed rows survive the re-render.
            try:
                raw = json.loads(request.POST.get("custom_fields_json") or "[]")
                fields = raw if isinstance(raw, list) else []
            except (json.JSONDecodeError, TypeError):
                fields = []
        else:
            old = schema.fields or []
            changed = (custom_fields.definition_signature(parsed)
                       != custom_fields.definition_signature(old))
            removed = {f.get("key") for f in old} - {f["key"] for f in parsed}
            n_rows = model.objects.count() if changed else 0
            if n_rows > 0 and request.POST.get("confirm_fields") != "1":
                affected_count, fields = n_rows, parsed
                drops_values = bool(removed or custom_fields.became_date(old, parsed))
            else:
                schema.fields = parsed
                schema.save()
                # Deleted rows too, or a restore brings the old values back. Accounts have no trash.
                rows = getattr(model, "all_objects", model.objects).all()
                if removed:
                    custom_fields.purge_values(custom_fields.objects_with_values(rows, removed), removed)
                _clear_non_dates(rows, old, parsed)
                ok(request, _("Custom fields saved"))
                return _hx_redirect(request, list_route)

    return render(request, "inventory/field_schema_form.html", {
        **_section(entity),
        "title": _("Edit custom fields"),
        "custom_fields_data": fields,
        "affected_count": affected_count,
        "fields_ask": ask(affected_count) % {"n": affected_count},
        "drops_values": drops_values,
    })


# ---------------------------------------------------------------------------
# Import from CSV
# ---------------------------------------------------------------------------

_LOT_TAB = "lot"
_ASSEMBLY_TAB = "assembly"


# A part is named as the record page's tab it fills, then the words on that tab for its kind.
def _tab_part(tab, kind):
    return format_lazy("{} - {}", tab, kind)


_ADD_ITEMS = gettext_lazy("Add items")

# Each invoice line template: label, kind of line, and the cells it reads, True where a row must fill it.
_LINE_TEMPLATES = {
    "new": (_tab_part(_ADD_ITEMS, gettext_lazy("Create")), InvoiceLine.Kind.NEW,
            {"item_blueprint_name": True, "quantity": True, "unit_price": True, "warehouse_location_name": False}),
    "existing": (_tab_part(_ADD_ITEMS, gettext_lazy("Link existing individual items")), InvoiceLine.Kind.EXISTING,
                 {"item_name": True, "unit_price": True}),
    "lot": (_tab_part(_ADD_ITEMS, gettext_lazy("Link existing lot items")), _LOT_TAB,
            {"item_name": True, "quantity": True, "unit_price": True}),
    "assembly": (_tab_part(_ADD_ITEMS, gettext_lazy("Link existing assemblies")), _ASSEMBLY_TAB,
                 {"assembly_name": True, "unit_price": True}),
    "nonstock": (_tab_part(_ADD_ITEMS, gettext_lazy("Non-stock")), InvoiceLine.Kind.NONSTOCK,
                 {"description": True, "quantity": True, "unit_price": True}),

    # No one kind: a row adds shipping, VAT or both, through _vat_shipping_row.
    "vat_shipping": (_tab_part(_ADD_ITEMS, gettext_lazy("VAT/Shipping")), None, {"vat": False, "shipping": False}),
}

_IMPORTS = {
    "individual": {"form": ItemForm, "area": "items",
                   "route": "inventory:individual_item_list", "skip": {"quantity"},
                   "tracking": ItemBlueprint.Tracking.INDIVIDUAL},

    # ItemForm.clean forces a lot's flags and user off, so they are not offered.
    "lot": {"form": ItemForm, "area": "items", "route": "inventory:lot_item_list",
            "skip": {"reserved", "faulty", "retired", "customer", "assigned_user", "due_date"},
            "tracking": ItemBlueprint.Tracking.LOT},
    "individual_blueprints": {"form": ItemBlueprintForm, "area": "item_blueprints",
                              "route": "inventory:individual_blueprint_list", "skip": {"tracking"},
                              "tracking": ItemBlueprint.Tracking.INDIVIDUAL,
                              "parts": {"rows": gettext_lazy("Blueprints"),
                                        "prices": gettext_lazy("Suppliers & Pricing"),
                                        "fields": gettext_lazy("Custom fields")}},
    "lot_blueprints": {"form": ItemBlueprintForm, "area": "item_blueprints",
                       "route": "inventory:lot_blueprint_list", "skip": {"tracking"},
                       "tracking": ItemBlueprint.Tracking.LOT,
                       "parts": {"rows": gettext_lazy("Blueprints"), "prices": gettext_lazy("Suppliers & Pricing"),
                                 "fields": gettext_lazy("Custom fields")}},
    "assembly": {"form": AssemblyForm, "area": "assemblies", "route": "inventory:assembly_list",
                 "parts": {"rows": gettext_lazy("Assemblies"),
                           "members": _tab_part(_ADD_ITEMS, gettext_lazy("Existing items")),
                           "missing": _tab_part(_ADD_ITEMS, gettext_lazy("Create missing items"))}},
    "assemblyblueprint": {"form": AssemblyBlueprintForm, "area": "assembly_blueprints",
                          "route": "inventory:assembly_blueprint_list",
                          "parts": {"rows": gettext_lazy("Blueprints"),
                                    "fields": gettext_lazy("Custom fields"),
                                    "materials": gettext_lazy("Add blueprints")}},
    "invoice": {"form": InvoiceForm, "area": "invoices", "route": "inventory:invoice_list",
                "parts": {"rows": gettext_lazy("Invoices"),
                          **{key: label for key, (label, _kind, _reads) in _LINE_TEMPLATES.items()},
                          "fields": gettext_lazy("Custom fields")}},
    "maintenance": {"form": MaintenanceForm, "area": "maintenance",
                    "route": "inventory:maintenance_list",
                    "parts": {"rows": gettext_lazy("Maintenance records"), "checklist": gettext_lazy("Checklist"),
                              "fields": gettext_lazy("Custom fields")}},
    "category": {"form": CategoryForm, "area": "categories", "route": "inventory:category_list",
                 "parts": {"rows": gettext_lazy("Categories"), "fields": gettext_lazy("Custom fields")}},
    "partner": {"form": PartnerForm, "area": "partners", "route": "inventory:partner_list",
                "parts": {"rows": gettext_lazy("Partners"), "fields": gettext_lazy("Custom fields")}},
    "location": {"form": LocationForm, "area": "locations", "route": "inventory:location_list",
                 "parts": {"rows": gettext_lazy("Locations"), "fields": gettext_lazy("Custom fields")}},
    "customer": {"form": CustomerForm, "area": "customers", "route": "inventory:customer_list",
                 "parts": {"rows": gettext_lazy("Customers"), "fields": gettext_lazy("Custom fields")}},

    # No area: the list is admin-only. Admin and the rungs are the Permissions template's, as on the tabs.
    "user": {"form": UserCreateForm, "area": None, "route": "inventory:user_list", "skip": {"is_superuser"},
             "parts": {"rows": gettext_lazy("Users"), "permissions": gettext_lazy("Permissions"),
                       "fields": gettext_lazy("Custom fields")}},
}

# A CSV cannot carry a file, and a mode switch is never a column: the cell it governs says which.
_IMPORT_SKIP = {"image", "assign_mode", "target_mode", "maintainer"}

# The first of these fields the form has places the column.
_IMPORT_MERGED = {
    "assigned_to": ("assigned_location", "assigned_user"),
    "serviced": ("serviced_assembly", "serviced_item"),
    "maintainer": ("maintainer_users", "maintainer_partner", "maintainer_other"),
}
_IMPORT_BLUEPRINTED = ("individual", "lot", "assembly")

_BLUEPRINT_COLUMNS = {ItemBlueprint: "item_blueprint", AssemblyBlueprint: "assembly_blueprint"}
_IMPORT_PARTS = {"prices": SupplierPriceForm, "fields": CustomFieldForm,
                 "materials": AssignedBlueprintForm, "members": AssignedItemForm, "missing": MissingItemForm,
                 "checklist": ChecklistEntryForm, "permissions": PermissionImportForm,
                 **dict.fromkeys(_LINE_TEMPLATES, InvoiceItemForm)}

# The tab a part's rows land on, worded as its own save logs it.
_IMPORT_LOGGED = {"prices": gettext_noop("Suppliers & pricing"), "fields": gettext_noop("Custom fields"),
                  "checklist": gettext_noop("Checklist"), "permissions": gettext_noop("Permissions")}

# (owner column, item column): a file may name an item once per owner.
_IMPORT_OWNED = {"members": ("assembly_name", "item_name"),
                 "materials": ("assembly_blueprint_name", "item_blueprint_name"),
                 "checklist": ("maintenance_name", "text")}
_IMPORT_SHOWN = 100


def _can_add_rows(user, spec):
    if spec["area"] is None:
        return user.is_active and user.is_superuser
    return user.can_add(spec["area"])


# Every import route is named after its list's, and so is a default thumbnail's.
def _import_button(request, kind):
    spec = _IMPORTS[kind]
    off = "" if _can_add_rows(request.user, spec) else (
        perms.needs(perms.Level.EDIT, spec["area"]) if spec["area"] else perms.why(perms.Level.EDIT))
    ctx = {"csv_import_url": reverse(spec["route"].replace("_list", "_import")), "csv_import_off": off}
    if kind in DEFAULT_THUMBNAIL_LISTS:
        ctx["thumbnail_url"] = reverse(spec["route"].replace("_list", "_thumbnail"))
    return ctx


def _import_form(kind, data=None):
    form = _IMPORTS[kind]["form"]
    bound = {"data": data, "files": {}} if data is not None else {}
    if form in (ItemForm, ItemBlueprintForm):
        return form(**bound, tracking=_import_tracking(kind))
    return form(**bound)


def _import_tracking(kind):
    return _IMPORTS[kind].get("tracking")


def _import_own(kind):
    model = _IMPORTS[kind]["form"]._meta.model
    if model is ItemBlueprint:
        return model.objects.filter(tracking=_import_tracking(kind))
    return model.objects.all()


def _import_part(kind, what, data=None):
    form = _IMPORT_PARTS[what]

    # A list with a schema of its own (_SCHEMA_ENTITIES) has no blueprint for a field to name.
    if what == "prices" or (what == "fields" and kind not in _SCHEMA_ENTITIES):
        return form(data, blueprints=_import_own(kind))
    return form(data)


def _import_blueprints(kind):
    if kind == "assembly":
        return AssemblyBlueprint.objects.all()
    return ItemBlueprint.objects.filter(tracking=_import_tracking(kind))


# Posted along with the file too, so a failed import still lists the blueprint's columns.
def _import_blueprint(request, kind):
    if kind not in _IMPORT_BLUEPRINTED:
        return None
    picked = request.POST.get("blueprint") or request.GET.get("blueprint") or ""
    blueprints = _import_blueprints(kind)
    return (blueprints.filter(pk=picked).first() if picked.isdigit() else None) or blueprints.first()


# ---------------------------------------------------------------------------
# Columns and rules
# ---------------------------------------------------------------------------

# Cells each custom-field type reads, beside label and blueprint.
_FIELD_READS = {"text": {"type": False, "unique": False}, "checkbox": {"type": False},
                "radio": {"type": False, "options": False}, "dropdown": {"type": False, "options": False},
                "date": {"type": False}}


# The field types a Custom fields template's "Template for" offers, as (key, label).
def _import_variants(what):
    if what == "fields":
        return list(custom_fields.type_labels().items())
    return None


# A column naming another record says which kind it is, so "name" alone only ever means the row's own.
def _import_column(name, field):
    if not isinstance(field, forms.ModelChoiceField) or field.queryset.model.NAME_FIELD != "name":
        return name
    return (_BLUEPRINT_COLUMNS[field.queryset.model] if name == "blueprint" else name) + "_name"


def _import_columns(kind, definitions=(), what="", variant=""):
    skip = _IMPORT_SKIP | _IMPORTS[kind].get("skip", set())
    form = _import_part(kind, what) if what in _IMPORT_PARTS else _import_form(kind)
    rules = _import_rules(kind, what, variant)
    merged = {f: column for column, fields in _IMPORT_MERGED.items() for f in fields}

    # A merged column's lead holds only while it still merges: a lot's assigned_to has no user.
    leads = {"assigned_to": _("Location name, or user email address"),
             "serviced": _("Assembly or individual item name"),
             "maintainer": _("User emails separated by |, a partner name, or any other text"),
             "supplier_name": _("Partner name (must be supplier)"),
             "manufacturer_name": _("Partner name (must be manufacturer)"),
             "unit_price": _("Price per one"),
             "shipping": _("Shipping price"),
             "vat": _("The VAT amount")}
    cols = []
    for name, field in form.fields.items():
        column = merged.get(name) or _import_column(name, field)
        if name in skip or any(c["name"] == column for c in cols):
            continue
        fields = {f: form.fields[f] for f in _IMPORT_MERGED.get(column, (name,))
                  if f in form.fields and f not in skip}
        blank = _import_default(field)

        # A record needs a target and a maintainer, and a lot a quantity, which their forms say only in clean.
        cols.append({"name": column, "field": field, "post": name, "fields": fields, "blank": blank,
                     "required": (field.required and not blank)
                     or column in ("serviced", "maintainer") or (kind == "lot" and column == "quantity"),
                     "unique": bool(getattr(field, "is_unique", False)),
                     "hint": _import_hint(field, blank, rules.get(column, ()),
                                          leads.get(column, "") if len(fields) > 1
                                          or column not in _IMPORT_MERGED else "")})
    for f in definitions:
        cols.append({"name": "cf_" + f["key"], "field": None, "fields": {},
                     "blank": "", "required": False,
                     "unique": f.get("type") == "text" and bool(f.get("unique")),
                     "hint": _import_cf_hint(f)})
    # A template for one kind of row lists only the cells that kind reads.
    reads = _LINE_TEMPLATES[what][2] if what in _LINE_TEMPLATES else _FIELD_READS.get(variant)
    if reads is not None:
        cols = [{**c, "required": c["required"] or reads.get(c["name"], False)}
                for c in cols if c["required"] or c["name"] in reads]
    if variant:
        # A rule on the type column replaces the value it takes: "Date in YYYY-MM-DD format".
        cols = [{**c, "hint": _import_hint(None, "", rules.get("type") or [variant])} if c["name"] == "type" else c
                for c in cols]
    return cols


# A falsy start is no default: a blank cell posts nothing.
def _import_default(field):
    value = field.initial() if callable(field.initial) else field.initial
    if not value:
        return ""
    if value is True:
        return "true"
    if isinstance(value, datetime.date):
        return day(value)
    if isinstance(field, forms.ModelChoiceField):
        obj = field.queryset.filter(pk=value).first()
        return getattr(obj, obj.NAME_FIELD) if obj else ""
    return str(value)


# A rule for a column of warehouse locations only, said beside its default, which is one.
_WAREHOUSE_ONLY = object()


# Guide sentences only: every rule here is enforced elsewhere, mostly by the forms.
def _import_rules(kind, what="", variant=""):
    if what in _LINE_TEMPLATES:
        return _line_rules(what)
    if what == "prices":
        return {"supplier_name": [_("A supplier new to the blueprint is added last in its order")],
                "min_qty": [_("A tier the blueprint already has from this supplier at this quantity "
                              "gets the new price"),
                            _("A supplier new to the blueprint also gets a tier at 1")],
                "unit_price": [_("Blank keeps the tier's price, or leaves a new tier unpriced")],
                "lead_time_days": [_("The supplier's, not the tier's, so rows of one supplier must agree"),
                                   _("Blank keeps it, or means 0 for a supplier new to the blueprint")],
                "supplier_code": [_("The supplier's, not the tier's, so rows of one supplier must agree"),
                                  _("Blank keeps it")]}
    if what == "fields":
        return {"label": [_("A label the list already has changes that field, and a blank cell keeps its "
                            "value") if kind in _SCHEMA_ENTITIES else
                          _("A label the blueprint already has changes that field, and a blank cell "
                            "keeps its value"),
                          _("A field the file leaves out is kept")],
                "options": [_("Separated by |")],
                "type": [_("Date in %(format)s format") % {"format": dates.current()}] if variant == "date" else []}
    if what == "materials":
        return {"item_blueprint_name": [_("A blueprint already added gets the new amount"),
                                        _("A blueprint the file leaves out is kept")]}
    if what == "members":
        return {"quantity": [_("How much of a lot, or 1 for an individual item")]}
    if what == "missing":
        return {"item_blueprint_name": [_("One the assembly's blueprint asks for")],
                "quantity": [_("How much of a lot, or how many individual items"),
                             _("At most what the assembly still misses")],
                "warehouse_location_name": [_WAREHOUSE_ONLY]}
    if what == "checklist":
        return {"text": [_("Text already on the checklist updates that entry"),
                         _("An entry the file leaves out is kept")],
                "done": [_("Blank means false, or keeps an entry already there as it is")]}
    if what == "permissions":
        keep = _("Blank keeps it")
        return {"email": [_("An account already in the list")],
                "admin": [keep, _("On a true row, leave every level blank: an administrator has them all")],
                **{area: [keep] for area, _label in perms.AREAS}}
    rules = {}
    if kind in _IMPORT_BLUEPRINTED:
        rules["name"] = [_("Blank means <blueprint name> #<ID>")]
    if kind == "user":
        rules["email"] = [_("A new account is emailed a link to choose a password") if mail.enabled() else
                          _("A new account's set up password link is on its Actions tab")]
        return rules
    if kind == "maintenance":
        rules["completed_on"] = [_("Required with status done, and only then")]
    if kind == "invoice":
        rules["supplier_name"] = [_("Required with type purchase, and only then")]
        rules["customer_name"] = [_("Required with type sale, and only then")]
        rules["assigned_to"] = [_("With type sale only: a non-warehouse location or a user, where the stock it "
                                  "links goes")]
    if kind in ("individual", "assembly"):
        rules["due_date"] = [_("Only with a user or a non-warehouse location in assigned_to")]
    if kind == "lot":
        rules["assigned_to"] = [_WAREHOUSE_ONLY]
        whole = [u for u in ItemBlueprint.Unit.values if u not in DECIMAL_UNITS]
        rules["quantity"] = [_("Whole for a blueprint counted in %(units)s") % {"units": ", ".join(whole)}]
    return rules


def _import_hint(field, blank, rules=(), lead=""):
    hint = ""
    if lead:
        hint = lead
    elif isinstance(field, forms.BooleanField):
        hint = _("true/false")
    elif isinstance(field, forms.ModelChoiceField):
        hint = sentence(field.queryset.model, "column")
        if isinstance(field, forms.ModelMultipleChoiceField):
            hint = _("%(what)s, one or several separated by |") % {"what": hint}
    elif isinstance(field, forms.DecimalField):
        hint = _("Number")
    elif isinstance(field, forms.IntegerField):  # after DecimalField, its subclass
        hint = _("Whole number")
    elif isinstance(field, forms.DateField):
        hint = dates.current()
    elif isinstance(field, forms.ChoiceField):
        # The stored value, not the label: it is what goes in the cell.
        hint = "/".join(str(v) for v, _label in field.choices if v != "")
    warehouse = _WAREHOUSE_ONLY in rules
    sentences = [hint] if hint else []
    if blank:
        shown = blank
        if isinstance(field, forms.DateField) and callable(field.initial):
            shown = _("today")
        sentences.append((_("Blank means %(value)s (warehouse location)") if warehouse
                          else _("Blank means %(value)s")) % {"value": shown})
    elif warehouse:
        sentences.append(_("A warehouse location"))
    sentences.extend(r for r in rules if r is not _WAREHOUSE_ONLY)
    return ". ".join(sentences) + ("." if len(sentences) > 1 else "")


def _import_cf_hint(f):
    if f.get("type") == "checkbox":
        return _("true/false")
    if f.get("type") == "date":
        return dates.current()
    if f.get("type") in custom_fields.HAS_OPTIONS:
        return ", ".join(f.get("options") or [])
    return ""


def _import_modes(kind, cells):
    data = {}
    if _IMPORTS[kind]["form"] is ItemBlueprintForm:
        data["tracking"] = _import_tracking(kind)
    if kind == "user":
        data["is_superuser"] = "False"

    # MaintenanceForm.clean drops the date of a record that is not done, which a file must not do quietly.
    if kind == "maintenance" and cells.get("completed_on") and cells.get("status") != Maintenance.Status.DONE:
        return None, _("Fill completed_on only on a row whose status is done.")

    # InvoiceForm.clean drops the other type's partner, for the same reason.
    if kind == "invoice" and (cells.get("type") or Invoice.Type.PURCHASE) in Invoice.Type.values:
        sale = cells.get("type") == Invoice.Type.SALE
        if sale and cells.get("supplier_name"):
            return None, _("Fill supplier_name only on a row whose type is purchase.")
        if not sale and cells.get("customer_name"):
            return None, _("Fill customer_name only on a row whose type is sale.")
        if not sale and cells.get("assigned_to"):
            return None, _("Fill assigned_to only on a row whose type is sale.")

    # The forms drop a due date in a warehouse, for the same reason; an unknown location is reported later.
    held = cells.get("assigned_to") or ""
    if cells.get("due_date") and not csv_import.is_email(held):
        loc = Location.objects.filter(name__iexact=held).first() if held else None
        if not held or (loc is not None and loc.warehouse):
            return None, _("Fill due_date only on a row assigned to a user or a non-warehouse location.")
    return data, None


# ---------------------------------------------------------------------------
# Reading cells
# ---------------------------------------------------------------------------

def _import_ref(field, text):
    model = field.queryset.model
    pk = (model.objects.filter(**{model.NAME_FIELD + "__iexact": text})
          .values_list("pk", flat=True).first())

    # Only an unnamed row goes by its shown name, "Invoice #12", so a typed name never hits another row.
    _head, sep, tail = text.rpartition(" #")
    if pk is None and sep and tail.isdigit():
        obj = model.objects.filter(pk=int(tail), **{model.NAME_FIELD: ""}).first()
        if obj is not None and obj.display_name.lower() == text.lower():
            pk = obj.pk
    if pk is None:
        raise ValueError(sentence(model, "missing") % {"value": text})
    return str(pk)


# An email is a user, anything else a location: no name can be an email (csv_import.not_email).
def _import_assigned(col, text):
    if not text:
        return {"assign_mode": "location"}
    if not csv_import.is_email(text):
        return {"assign_mode": "location",
                "assigned_location": _import_ref(col["fields"]["assigned_location"], text)}
    if "assigned_user" not in col["fields"]:
        raise ValueError(_("A lot goes to a warehouse location, not a user."))
    return {"assign_mode": "user", "assigned_user": _import_ref(col["fields"]["assigned_user"], text)}


# Names are unique across the two (SHARED_NAMES), so the order decides nothing.
def _import_serviced(col, text):
    if not text:
        raise ValueError(_("Enter the name of an assembly or an individual item."))
    for mode, name, model in (("assembly", "serviced_assembly", Assembly), ("item", "serviced_item", Item)):
        pk = model.objects.filter(name__iexact=text).values_list("pk", flat=True).first()
        if pk is not None:
            return {"target_mode": mode, name: str(pk)}
    raise ValueError(_('There is no assembly or item "%(value)s".') % {"value": text})


# Text naming no partner, a misspelt one included, is an Other maintainer: the file is the user's to check.
def _import_maintainer(col, text):
    words = csv_import.split(text)
    if not words:
        return {"maintainer": Maintenance.Maintainer.USERS}
    if all(csv_import.is_email(w) for w in words):
        return {"maintainer": Maintenance.Maintainer.USERS,
                "maintainer_users": [_import_ref(col["fields"]["maintainer_users"], w) for w in words]}
    pk = Partner.objects.filter(name__iexact=text).values_list("pk", flat=True).first()
    if pk is not None:
        return {"maintainer": Maintenance.Maintainer.PARTNER, "maintainer_partner": str(pk)}
    return {"maintainer": Maintenance.Maintainer.OTHER, "maintainer_other": text}


_IMPORT_READERS = {"assigned_to": _import_assigned, "serviced": _import_serviced,
                   "maintainer": _import_maintainer}


def _import_cell(field, text):
    if not text:
        return None
    if isinstance(field, forms.BooleanField):
        # "" rather than None, so "false" unticks a row being updated.
        return "on" if csv_import.boolean(text) else ""
    if isinstance(field, forms.ModelMultipleChoiceField):
        return [_import_ref(field, t) for t in csv_import.split(text)]
    if isinstance(field, forms.ModelChoiceField):
        return _import_ref(field, text)
    if isinstance(field, forms.DecimalField):
        return csv_import.decimal(text)
    if isinstance(field, forms.DateField):
        return csv_import.date(text)
    return text


# Stricter than custom_fields.coerce, which quietly blanks a value that is not one of the options.
def _import_values(obj, cells):
    bp = obj.blueprint
    fields = [f for f in bp.custom_fields or [] if f.get("key")]
    keys = {f["key"] for f in fields}
    errors = [(name, _("%(bp)s has no such field. Leave it blank on this row.") % {"bp": bp.name})
              for name, text in cells.items()
              if name.startswith("cf_") and text and name[3:] not in keys]
    values = {}
    for f in fields:
        name, text = "cf_" + f["key"], cells.get("cf_" + f["key"], "")
        if f.get("type") == "checkbox":
            try:
                values[f["key"]] = csv_import.boolean(text)
            except ValueError as e:
                errors.append((name, str(e)))
            continue
        if f.get("type") == "date":
            try:
                values[f["key"]] = csv_import.date(text) if text else ""
            except ValueError as e:
                errors.append((name, str(e)))
            continue
        opts = f.get("options") or []
        if f.get("type") in custom_fields.HAS_OPTIONS and text and text not in opts:
            errors.append((name, _("Enter one of: %(opts)s.") % {"opts": ", ".join(opts)}))
            continue
        value = values[f["key"]] = custom_fields.coerce(f, text)

        # Rows saved earlier in the file count, which is what catches a value repeated within it.
        if (f.get("type") == "text" and f.get("unique") and value
              and type(obj).objects.filter(blueprint=bp, **{f"field_values__{f['key']}__iexact": value}).exists()):
            errors.append((name, _("Another row of this blueprint already uses this value.")))
    return values, errors


# A field limited to one role says which, as its Note does.
_IMPORT_REFUSED = {"supplier": gettext_lazy("This partner is not a supplier."),
                   "manufacturer": gettext_lazy("This partner is not a manufacturer."),
                   "warehouse_location": gettext_lazy("This location is not a warehouse location.")}


def _import_refusals(form):
    for name, field in form.fields.items():
        if isinstance(field, forms.ModelChoiceField):
            field.error_messages["invalid_choice"] = (_IMPORT_REFUSED.get(name)
                                                      or sentence(field.queryset.model, "refused"))
    return form


def _import_errors(form, columns, bad):
    names = {c["name"] for c in columns}
    column_of = {f: c["name"] for c in columns for f in c["fields"]}
    errors, reported = list(bad.items()), set(bad)
    for name, msgs in form.errors.items():
        name = column_of.get(name, name)
        if name not in names:
            errors += [(None, msg) for msg in msgs]
        elif name not in reported:
            # One problem per column, so an unreadable cell is not reported again as "required".
            errors.append((name, msgs[0]))
            reported.add(name)
    return errors


# ---------------------------------------------------------------------------
# Record and part rows
# ---------------------------------------------------------------------------

# Create only: a name already in use is refused by the form's own unique-name rule.
def _import_row(kind, cells, columns, state):
    model = _IMPORTS[kind]["form"]._meta.model
    name = (cells.get(model.NAME_FIELD) or "").strip()

    # The form reads "<blueprint> #<id>" as its page's prefilled guess, and would make a new row instead.
    owner = name_owner(model, name) if name and issubclass(model, GeneratedNameMixin) else None
    if owner is not None:
        return [(model.NAME_FIELD, sentence(owner, "taken" if owner is model else "taken_by"))], None
    data, error = _import_modes(kind, cells)
    if error:
        return [(None, error)], None
    bad = {}
    for col in columns:
        if col["field"] is None:
            continue
        text = cells.get(col["name"]) or col["blank"]
        reader = _IMPORT_READERS.get(col["name"])
        try:
            posted = reader(col, text) if reader else {col["post"]: _import_cell(col["field"], text)}
        except ValueError as e:
            bad[col["name"]] = str(e)
            continue
        data.update({name: value for name, value in posted.items() if value is not None})
    form = _import_refusals(_import_form(kind, data))
    errors = _import_errors(form, columns, bad)
    if errors:
        return errors, None
    if kind in _IMPORT_BLUEPRINTED:
        obj = form.save(commit=False)
        obj.field_values, errors = _import_values(obj, cells)
        if errors:
            return errors, None

        # No adopt_blueprint_image=False: a row has no picker to empty, so it takes the blueprint's.
        obj.save()
    else:
        obj = form.save()
    _log_created(obj)
    if kind == "maintenance":
        _log_on_unit(obj, "unit_created")
    if kind == "user":
        state["accounts"].append(obj)
    return [], "created"


def _import_part_row(kind, what, cells, columns, fill=True):
    data, bad = {}, {}
    for col in columns:
        try:
            value = _import_cell(col["field"], cells.get(col["name"]) or (col["blank"] if fill else ""))
        except ValueError as e:
            bad[col["name"]] = str(e)
            continue
        if value is not None:
            data[col["post"]] = value
    form = _import_refusals(_import_part(kind, what, data))
    return form, _import_errors(form, columns, bad)


def _price_row(kind, number, cells, columns, state):
    form, errors = _import_part_row(kind, "prices", cells, columns)
    if errors:
        return errors, None
    bp, supplier, lead, code = (form.cleaned_data[k]
                                for k in ("blueprint", "supplier", "lead_time_days", "supplier_code"))
    if lead is not None:
        first, given = state["leads"].setdefault((bp.pk, supplier.pk), (number, lead))
        if given != lead:
            return [("lead_time_days", _("Row %(row)d gives this supplier a different lead time.")
                     % {"row": first})], None
    if code:
        first, given = state["codes"].setdefault((bp.pk, supplier.pk), (number, code))
        if given != code:
            return [("supplier_code", _("Row %(row)d gives this supplier a different supplier code.")
                     % {"row": first})], None
    moved = False
    min_qty, price = form.cleaned_data["min_qty"], form.cleaned_data["unit_price"]
    option = bp.supplier_options.filter(supplier=supplier).first()
    if option is None:
        last = bp.supplier_options.aggregate(m=Max("position"))["m"] or 0
        option = BlueprintSupplier.objects.create(blueprint=bp, supplier=supplier, lead_time_days=lead or 0,
                                                  supplier_code=code, position=last + 1)
        if min_qty != 1:
            PriceTier.objects.create(blueprint_supplier=option, min_qty=1, unit_price=None)
    elif (lead is not None and option.lead_time_days != lead) or (code and option.supplier_code != code):
        if lead is not None:
            option.lead_time_days = lead
        if code:
            option.supplier_code = code
        option.save()
        moved = True
    tier = option.price_tiers.filter(min_qty=min_qty).first()
    if tier is None:
        PriceTier.objects.create(blueprint_supplier=option, min_qty=min_qty, unit_price=price)
        outcome = "updated" if moved else "created"
    elif price is not None and tier.unit_price != price:
        tier.unit_price = price
        tier.save()
        outcome = "updated"
    else:
        outcome = "updated" if moved else "unchanged"
    if outcome != "unchanged":
        state["touched"][bp.pk] = bp
    return [], outcome


# Not saved here: _import_file saves state["fields"] once per owner.
def _field_row(kind, cells, columns, state):
    form, errors = _import_part_row(kind, "fields", cells, columns, fill=False)
    if errors:
        return errors, None
    bp, label = form.cleaned_data.get("blueprint"), form.cleaned_data["label"]
    owner = bp or FieldSchema.load(kind)
    schema = state["fields"].get(owner.pk, getattr(owner, _import_schema_attr(owner)) or [])
    at = next((i for i, f in enumerate(schema) if (f.get("label") or "").lower() == label.lower()),
              len(schema))
    old = schema[at] if at < len(schema) else None
    given = {name: form.cleaned_data[name] for name in ("type", "options", "unique")
             if cells.get(name)}
    new = {**(old or {}), **given, "label": label}
    ftype = new.get("type") or "text"

    # Refused only when the file gives it: one kept from the stored field is dropped as the tab does.
    errors = [(name, msg) for name, msg, fits in (
        ("options", _("Only a radio or dropdown field has options."), ftype in custom_fields.HAS_OPTIONS),
        ("unique", _("Only a text field can be unique."), ftype == "text")) if given.get(name) and not fits]
    if errors:
        return errors, None
    schema, error = custom_fields.parse_definitions(json.dumps([*schema[:at], new, *schema[at + 1:]]))
    if error:
        return [("options", error)], None
    if old is not None and (custom_fields.definition_signature([old])
                            == custom_fields.definition_signature([schema[at]])):
        return [], "unchanged"
    state["fields"][owner.pk] = schema
    state["touched"][owner.pk] = owner
    filled = (_SCHEMA_BLUEPRINTS[bp._meta.model_name][1].objects.filter(blueprint=bp) if bp
              else _SCHEMA_ENTITIES[kind][0].objects.all())
    return [], ("updated" if old is not None or filled.exists() else "created")


def _import_schema_attr(owner):
    return "fields" if isinstance(owner, FieldSchema) else "custom_fields"


def _material_row(kind, cells, columns):
    form, errors = _import_part_row(kind, "materials", cells, columns)
    if errors:
        return errors, None
    blueprint, item_bp, amount = (form.cleaned_data[k] for k in ("assembly_blueprint", "item_blueprint", "amount"))
    line = blueprint.materials.filter(item_blueprint=item_bp).first()
    if line is not None:
        if line.qty == amount:
            return [], "unchanged"
        line.qty = amount
        line.save()
        return [], "updated"
    last = blueprint.materials.aggregate(m=Max("position"))["m"] or 0
    BlueprintMaterial.objects.create(assembly_blueprint=blueprint, item_blueprint=item_bp, qty=amount,
                                     position=last + 1)
    log_activity(blueprint, Verb.EDITED, "asks_for_added", target=item_bp, n=item_bp.name)
    return [], "created"


def _member_row(kind, cells, columns):
    form, errors = _import_part_row(kind, "members", cells, columns)
    if errors:
        return errors, None
    assembly, item, n = (form.cleaned_data[k] for k in ("assembly", "item", "quantity"))
    if item.is_individual and n != 1:
        return [("quantity", _("An individual item is one unit. Enter 1."))], None
    refusal, _done = _add_member(assembly, item, str(n))
    return ([(None, refusal)], None) if refusal else ([], "created")


def _missing_row(kind, cells, columns):
    form, errors = _import_part_row(kind, "missing", cells, columns)
    if errors:
        return errors, None
    assembly, bp, n, location = (form.cleaned_data[k] for k in (
        "assembly", "item_blueprint", "quantity", "warehouse_location"))

    # Security: creating stock takes Items, as Auto create missing items does.
    user = get_current_user()
    if user is None or not user.can_edit("items"):
        return [("item_blueprint_name", _("Creating new items needs Create/Edit on Items."))], None
    demand = _material_shortfall(assembly, bp)
    if demand is None:
        return [("item_blueprint_name", _("This assembly's blueprint does not ask for %(name)s. Add it to the "
                                "blueprint first.") % {"name": bp.name})], None
    need, have, short = demand
    unit = "" if bp.is_individual else " %s" % bp.unit
    if bp.fractional(n):
        return [("quantity", _("Enter a whole number."))], None
    if short <= 0:
        return [(None, _("%(name)s is already in: the build needs %(need)s%(unit)s and has %(have)s%(unit)s.")
                 % {"name": bp.name, "need": qty(need), "have": qty(have), "unit": unit})], None
    if n > short:
        return [("quantity", _("The build needs only %(short)s%(unit)s more of %(name)s.")
                 % {"short": qty(short), "unit": unit, "name": bp.name})], None
    location = location or _invoice_default_location(warehouse_only=True)
    if bp.is_individual:
        for _i in range(int(n)):
            _create_member(bp, assembly, location)
    else:
        _create_lot_stock(bp, assembly, n, location)
    return [], "created"


# ---------------------------------------------------------------------------
# Invoice line rows
# ---------------------------------------------------------------------------

_STOCK_TABS = (InvoiceLine.Kind.NEW, InvoiceLine.Kind.EXISTING, _LOT_TAB, _ASSEMBLY_TAB)


# A purchase brings stock in, new or linked; a sale only links stock that exists, assemblies included.
def _add_tabs(invoice):
    if invoice.is_sale:
        return (InvoiceLine.Kind.EXISTING, _LOT_TAB, _ASSEMBLY_TAB)
    return (InvoiceLine.Kind.NEW, InvoiceLine.Kind.EXISTING, _LOT_TAB)


def _off_tab(invoice):
    return (_("A sale only links stock that exists") if invoice.is_sale
            else _("Only a sale links assemblies"))


# Where a sale sends the stock it links. None while Assign to is unset, or names a location deleted since.
def _sale_place(invoice):
    loc = invoice.assigned_location
    if loc is not None and loc.deleted_at is None:
        return loc
    return invoice.assigned_user


# Why a sale cannot take stock of this add method, or "". Security: selling moves or empties stock, so it takes
# that area's Create/Edit, as the item and assembly pages would, beside the invoice's own.
def _sale_off(user, invoice, kind):
    if not invoice.is_sale or kind not in (InvoiceLine.Kind.EXISTING, _LOT_TAB, _ASSEMBLY_TAB):
        return ""
    why = _sale_perm(user, kind)
    if not why and kind != _LOT_TAB and _sale_place(invoice) is None:
        why = _("Set Assign to on the Edit tab first")
    return why


def _sale_perm(user, kind):
    return perms.why_not(user, [("assemblies" if kind == _ASSEMBLY_TAB else "items",)], perms.Level.EDIT)


def _no_place(invoice):
    return _("%(invoice)s has no Assign to, so what it sells has nowhere to go. Set it on its Edit tab.") % {
        "invoice": invoice.display_name}


def _line_rules(template):
    rules = {}
    if template == "new":
        rules["warehouse_location_name"] = [_WAREHOUSE_ONLY]
    if template == "existing":
        rules["item_name"] = [_("Individual item name")]
    if template == "lot":
        rules["item_name"] = [_("Lot item name")]
        rules["quantity"] = [_("On a purchase, at most what of the lot is not on an invoice yet. On a sale, at "
                               "most what it holds")]
    if template == "assembly":
        rules["assembly_name"] = [_("A completed assembly, on a sale only")]
    if template == "vat_shipping":
        rules["vat"] = [_("For a rate, which calculates the VAT from goods and shipping, the number must end with %, "
                          "with or without a space: 20% or 20 %")]
    return rules


# The price is the file's, never the catalog's, so a row merging into a line must give that line's price.
def _line_row(kind, template, number, cells, columns, state):
    form, errors = _import_part_row(kind, template, cells, columns)
    if errors:
        return errors, None
    invoice, name, assembly_name, text, bp, n, paid, location = (form.cleaned_data[k] for k in (
        "invoice", "item_name", "assembly_name", "description", "blueprint", "quantity", "unit_price",
        "warehouse_location"))
    _label, tab, reads = _LINE_TEMPLATES[template]
    sale = invoice.is_sale
    if tab in _STOCK_TABS and tab not in _add_tabs(invoice):
        return [("invoice_name", "%s: %s." % (invoice.display_name, _off_tab(invoice)))], None
    needed = {"item_name": _("Enter the name of the item to link."),
              "assembly_name": _("Enter the name of the assembly to sell."),
              "description": _("Describe the item."),
              "item_blueprint_name": _("Choose the blueprint to create stock from."),
              "quantity": _("Enter the quantity."),
              "unit_price": _("Enter the unit price.")}
    missing = [(c, needed[c]) for c, must in reads.items() if must and not cells.get(c)]
    if missing:
        return missing, None
    why = _sale_perm(get_current_user(), tab) if sale and tab in _STOCK_TABS else ""
    if why:
        return [(None, why)], None
    if sale and tab in (InvoiceLine.Kind.EXISTING, _ASSEMBLY_TAB) and _sale_place(invoice) is None:
        return [("invoice_name", _no_place(invoice))], None
    picked, pile, line_kind, abp = (), None, tab, None
    if tab == InvoiceLine.Kind.NEW:
        if bp.fractional(n):
            return [("quantity", _("Enter a whole number."))], None
    elif tab == _ASSEMBLY_TAB:
        found = Assembly.objects.select_related("blueprint").filter(name__iexact=assembly_name).first()
        if found is None:
            return [("assembly_name", _('There is no assembly "%(value)s".') % {"value": assembly_name})], None
        if not _sale_assemblies("").filter(pk=found.pk).exists():
            return [("assembly_name", (_("%(a)s is already sold.") if found.sale_line_id
                                       else _("%(a)s is not completed.")) % {"a": found.display_name})], None
        abp, line_kind, picked, n = found.blueprint, InvoiceLine.Kind.EXISTING, [found.pk], Decimal("1")
    elif tab in (InvoiceLine.Kind.EXISTING, _LOT_TAB):
        item = Item.objects.select_related("blueprint").filter(name__iexact=name).first()
        if item is None:
            return [("item_name", _('There is no item "%(value)s".') % {"value": name})], None
        if item.is_individual == (tab == _LOT_TAB):
            other = _LINE_TEMPLATES["existing" if item.is_individual else "lot"][0]
            return [("item_name", (_('%(item)s is an individual item. Use the "%(template)s" template.')
                                   if item.is_individual else
                                   _('%(item)s is a lot. Use the "%(template)s" template.'))
                     % {"item": item.display_name, "template": other})], None
        bp, line_kind = item.blueprint, InvoiceLine.Kind.EXISTING
        if tab == _LOT_TAB:
            pile = (_sale_lots("") if sale else _lot_piles()).filter(pk=item.pk).first()
            if bp.fractional(n):
                return [("quantity", _("Enter a whole number."))], None
            if sale and (pile is None or n > pile.stock):
                return [("quantity", _("Only %(q)s on hand") % {"q": qty(pile.stock if pile else 0)})], None
            if not sale and n > pile.room:
                return [("quantity", _lot_room_left(pile))], None
        elif sale and not _sale_candidates("").filter(pk=item.pk).exists():
            return [("item_name", _unsellable(item))], None
        elif not sale and not _line_candidates(invoice, "").filter(pk=item.pk).exists():
            return [("item_name", _("%(item)s is already on an invoice.") % {"item": item.display_name})], None
        else:
            picked, n = [item.pk], Decimal("1")
    into = _merge_target(invoice, line_kind, bp, pile, location, abp)
    if into is not None and into.unit_price != paid:
        if into.pk in state["priced"]:
            msg = _("Row %(row)d gives %(what)s a different unit price.") % {
                "row": state["priced"][into.pk], "what": into.label}
        elif into.unit_price is None:
            msg = _("%(what)s is already on this invoice with no unit price. Enter one on its Add items tab "
                    "first.") % {"what": into.label}
        else:
            msg = _("%(what)s is already on this invoice at %(price)s. A row adding to it must give the "
                    "same price.") % {"what": into.label, "price": price(into.unit_price)}
        return [("unit_price", msg)], None
    line, merged = _save_line(invoice, line_kind, bp, n, text=text, picked=picked,
                              paid=paid, pile=pile, location=location, abp=abp)
    if not merged:
        state["made"].add(line.pk)
    state["priced"].setdefault(line.pk, number)
    return [], "created" if line.pk in state["made"] else "updated"


# An invoice holds one shipping line and one VAT line, as the Add shipping and Add VAT buttons allow.
def _vat_shipping_row(kind, cells, columns):
    form, errors = _import_part_row(kind, "vat_shipping", cells, columns)
    if errors:
        return errors, None
    invoice, shipping, vat = (form.cleaned_data[k] for k in ("invoice", "shipping", "vat"))
    if shipping is None and vat is None:
        return [(None, _("Enter shipping or VAT."))], None
    taken = [(column, _line_taken(line_kind)) for column, line_kind, given in (
        ("shipping", InvoiceLine.Kind.SHIPPING, shipping), ("vat", InvoiceLine.Kind.VAT, vat))
        if given is not None and invoice.lines.filter(kind=line_kind).exists()]
    if taken:
        return taken, None
    if shipping is not None:
        _save_line(invoice, InvoiceLine.Kind.SHIPPING, None, Decimal("1"), paid=shipping)

    # A rate's amount is worked out by _save_line, and again whenever a line changes.
    if vat is not None:
        amount, rate = vat
        _save_line(invoice, InvoiceLine.Kind.VAT, None, Decimal("1"), paid=amount, vat_rate=rate)
    return [], "created"


# ---------------------------------------------------------------------------
# Permission and checklist rows
# ---------------------------------------------------------------------------

# The Permissions tab's guards, re-checked per row, so a file gets no further than the tab would.
def _permission_row(kind, cells, columns, state):
    form, errors = _import_part_row(kind, "permissions", cells, columns, fill=False)
    if errors:
        return errors, None
    target, said = form.cleaned_data["email"], form.cleaned_data["admin"]
    admin = said == "true" if said else target.is_superuser
    rungs = {area: PermissionImportForm.RUNGS[form.cleaned_data[area]]
             for area, _label in perms.AREAS if form.cleaned_data[area]}
    if admin and rungs:
        return [(area, _("An administrator already has every permission. Leave this blank, or set admin "
                         "to false.")) for area in rungs], None
    changed = {perms.FIELD[area]: level for area, level in rungs.items()
               if getattr(target, perms.FIELD[area]) != level}
    if admin != target.is_superuser:
        changed["is_superuser"] = admin
    if not changed:
        return [], "unchanged"
    actor = get_current_user()
    grant = _user_block(actor, target, "grant")
    if grant:
        return [(None, " ".join(grant))], None
    demote = _user_block(actor, target, "demote") if target.is_superuser and not admin else None
    if demote:
        return [("admin", " ".join(demote))], None
    for name, value in changed.items():
        setattr(target, name, value)
    state["touched"][target.pk] = target
    return [], "updated"


# Not saved here: _import_file saves state["checklists"] once per record.
def _checklist_row(kind, cells, columns, state):
    form, errors = _import_part_row(kind, "checklist", cells, columns, fill=False)
    if errors:
        return errors, None
    record, text, done = (form.cleaned_data[k] for k in ("maintenance", "text", "done"))
    rows = state["checklists"].setdefault(record.pk, [dict(r) for r in record.checklist or []])
    entry = next((r for r in rows if r["text"].lower() == text.lower()), None)
    if entry is None:
        rows.append({"text": text, "done": done})
        outcome = "created"
    elif not cells.get("done") or entry["done"] == done:
        return [], "unchanged"
    else:
        entry["done"] = done
        outcome = "updated"
    state["touched"][record.pk] = record
    return [], outcome


# ---------------------------------------------------------------------------
# Running an import
# ---------------------------------------------------------------------------

# A record named twice is refused: the repeat would quietly update what its first appearance wrote.
def _import_key(kind, what, cells):
    if what == "prices":
        try:
            qty = Decimal(csv_import.decimal(cells.get("min_qty") or "1"))
        except InvalidOperation:
            return None, None, ""
        if not (cells.get("item_blueprint_name") and cells.get("supplier_name") and qty.is_finite()):
            return None, None, ""
        return ((cells["item_blueprint_name"].lower(), cells["supplier_name"].lower(), qty), None,
                _("Row %(row)d already has this blueprint, supplier and min_qty."))
    if what == "fields" and kind in _SCHEMA_ENTITIES:
        return ((cells.get("label") or "").lower() or None, "label",
                _("Row %(row)d already has this label."))
    if what == "fields":
        owner = _BLUEPRINT_COLUMNS[_import_own(kind).model] + "_name"
        if not (cells.get(owner) and cells.get("label")):
            return None, None, ""
        return ((cells[owner].lower(), cells["label"].lower()), None,
                _("Row %(row)d already has this blueprint and label."))
    if what in _IMPORT_OWNED:
        owner, own = _IMPORT_OWNED[what]
        if not (cells.get(owner) and cells.get(own)):
            return None, None, ""
        repeat = {"members": _("Row %(row)d already has this assembly and item."),
                  "materials": _("Row %(row)d already has this assembly blueprint and item blueprint."),
                  "checklist": _("Row %(row)d already has this maintenance and text.")}[what]
        return (cells[owner].lower(), cells[own].lower()), own, repeat

    # Non-stock items may read alike, a lot or a blueprint may come in parts; a repeated individual item is refused.
    if what in _LINE_TEMPLATES or what == "missing":
        return None, None, ""
    key =_IMPORTS[kind]["form"]._meta.model.NAME_FIELD
    repeat = (_("Row %(row)d already has this email address.") if key == "email"
              else _("Row %(row)d already has this name."))
    return (cells.get(key) or "").lower() or None, key, repeat


def _import_file(kind, upload, what, columns, confirmed):
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    try:
        header, rows = csv_import.read(upload)
    except csv_import.CsvError as e:
        return [(None, None, str(e))], counts, []
    names = {c["name"] for c in columns}
    errors = [(1, name, _("Unknown column. The template lists the columns this import takes."))
              for name in header if name not in names]
    missing = [c["name"] for c in columns
               if c["required"] and c["field"] is not None and c["name"] not in header]
    errors += [(1, name, _("This column is required.")) for name in missing]
    if errors:
        return errors, counts, []
    seen = {}
    state = {"leads": {}, "codes": {}, "touched": {}, "fields": {}, "checklists": {}, "priced": {},
             "made": set(), "accounts": []}

    # All or nothing: every row is tried, so one pass reports every problem, and any problem rolls back.
    with transaction.atomic():
        for number, cells in rows:
            key, column, repeat = _import_key(kind, what, cells)
            if key in seen:
                errors.append((number, column, repeat % {"row": seen[key]}))
                continue
            if key is not None:
                seen[key] = number
            try:
                # A savepoint per row, so a constraint the forms do not check fails the row, not the file.
                with transaction.atomic():
                    if what == "prices":
                        found, outcome = _price_row(kind, number, cells, columns, state)
                    elif what == "fields":
                        found, outcome = _field_row(kind, cells, columns, state)
                    elif what == "materials":
                        found, outcome = _material_row(kind, cells, columns)
                    elif what == "members":
                        found, outcome = _member_row(kind, cells, columns)
                    elif what == "missing":
                        found, outcome = _missing_row(kind, cells, columns)
                    elif what == "vat_shipping":
                        found, outcome = _vat_shipping_row(kind, cells, columns)
                    elif what in _LINE_TEMPLATES:
                        found, outcome = _line_row(kind, what, number, cells, columns, state)
                    elif what == "checklist":
                        found, outcome = _checklist_row(kind, cells, columns, state)
                    elif what == "permissions":
                        found, outcome = _permission_row(kind, cells, columns, state)
                    else:
                        found, outcome = _import_row(kind, cells, columns, state)
            except IntegrityError:
                found, outcome = [(None, _("This row clashes with a record that already exists."))], None
            errors += [(number, col, msg) for col, msg in found]
            if outcome:
                counts[outcome] += 1

        # One save and one history row per owner; a list's own schema logs none, as its page does not.
        for owner in state["touched"].values():
            if what == "fields":
                before = getattr(owner, _import_schema_attr(owner)) or []
                setattr(owner, _import_schema_attr(owner), state["fields"][owner.pk])
                model = (_SCHEMA_BLUEPRINTS[owner._meta.model_name][1] if not isinstance(owner, FieldSchema)
                         else _SCHEMA_ENTITIES[kind][0])
                filled = getattr(model, "all_objects", model.objects).all()
                if not isinstance(owner, FieldSchema):
                    filled = filled.filter(blueprint=owner)
                _clear_non_dates(filled, before, state["fields"][owner.pk])
            elif what == "checklist":
                owner.checklist = state["checklists"][owner.pk]
            if what != "prices":
                owner.save()
            if not isinstance(owner, FieldSchema):
                log_activity(owner, Verb.EDITED, "edited", **_bulk_params([_IMPORT_LOGGED[what]], []))
        if errors or (counts["updated"] and not confirmed):
            transaction.set_rollback(True)
    return errors, counts, state["accounts"]


# As New user does, but one red toast for the whole file; every link is also on the account's Actions tab.
def _invite_imported(request, accounts):
    if not mail.enabled():
        return
    error = ""
    for target in accounts:
        try:
            passwords.send(target, passwords.CREATED)
        except mail.MailError as exc:
            error = str(exc)
    if error:
        fail(request, _("Email not sent: %(why)s") % {"why": error})


@login_required
def import_csv(request, kind):
    spec = _IMPORTS[kind]
    if not _can_add_rows(request.user, spec):
        return perms.refuse(request, perms.Level.EDIT)
    parts = spec.get("parts", {})
    own = next(iter(parts), "")
    what = request.POST.get("what") or request.GET.get("what") or ""
    what = what if what in parts else own
    blueprinted = kind in _IMPORT_BLUEPRINTED and what == own
    blueprint = _import_blueprint(request, kind) if blueprinted else None

    # Shapes the guide and the template only: a file may still mix them, each row read by its own.
    variants = dict(_import_variants(what) or ())
    variant = request.POST.get("variant") or request.GET.get("variant") or ""
    variant = variant if variant in variants else next(iter(variants), "")
    columns = _import_columns(kind, (blueprint.custom_fields or []) if blueprint else (), what, variant)
    if request.GET.get("template"):
        stem = "-".join(slugify(str(label)) for label in
                        (_SECTIONS[kind][0], parts.get(what) if what != own else None,
                         blueprint.name if blueprint else None, variants.get(variant)) if label)
        return export.rows_response([[c["name"] for c in columns]], f"{stem}-template.csv")
    errors, warning = [], ""
    if request.method == "POST":
        every = (custom_fields.merge_definitions(
                     _import_blueprints(kind).values_list("custom_fields", flat=True))
                 if blueprinted else ())
        confirmed = request.POST.get("confirm") == "1"
        errors, counts, accounts = _import_file(kind, request.FILES.get("file"), what,
                                                _import_columns(kind, every, what), confirmed)
        if errors:
            fail(request, _("Nothing imported"))
        elif counts["updated"] and not confirmed:
            warning = ngettext("This import will also update one existing row.",
                               "This import will also update %(n)d existing rows.",
                               counts["updated"]) % {"n": counts["updated"]}
        else:
            n = counts["created"] + counts["updated"]
            ok(request, ngettext("%(n)d row imported", "%(n)d rows imported", n) % {"n": n} if n
               else _("Nothing changed"))
            if accounts:
                _invite_imported(request, accounts)
            return _hx_redirect(request, spec["route"])

    # A POST swaps the dialog's body alone, so the chosen file stays in its input for the slider.
    return render(request, "inventory/_csv_import_body.html" if request.method == "POST"
                  else "inventory/_csv_import_modal.html", {
        "action": request.path,
        "template_url": request.path + "?template=1"
                        + (f"&blueprint={blueprint.pk}" if blueprint else "")
                        + (f"&what={what}" if what else "")
                        + (f"&variant={variant}" if variant else ""),
        "parts": list(parts.items()),
        "what": what,
        "blueprints": choices.ordered(_import_blueprints(kind)) if blueprinted else None,
        "blueprint": blueprint,
        "variants": list(variants.items()) or None,
        "variant": variant,
        "columns": columns,
        "errors": errors[:_IMPORT_SHOWN],
        "more": max(0, len(errors) - _IMPORT_SHOWN),
        "warning": warning,
    })


# ---------------------------------------------------------------------------
# Default thumbnails
# ---------------------------------------------------------------------------

# Keyed and gated as the list's Import button is, which it sits beside.
@login_required
def default_thumbnail(request, kind):
    spec = _IMPORTS[kind]
    if not _can_add_rows(request.user, spec):
        return perms.refuse(request, perms.Level.EDIT)
    obj = DefaultThumbnail.objects.filter(key=kind).first() or DefaultThumbnail(key=kind)
    form = DefaultThumbnailForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        ok(request, _("Default thumbnail saved"))
        return _hx_redirect(request, spec["route"])
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/_default_thumbnail_modal.html", {"form": form, "action": request.path})


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------

def _category_bar(rows):
    return [_fact(_("Categories"), rows.count())]


@login_required
def category_list(request):
    _recall(request, "category")
    q = (request.GET.get("q") or "").strip()
    qs = Category.objects.select_related("created_by", "updated_by").annotate(
        in_use=_in_use_annotation(Category))
    if q:
        # search_text holds the custom-field values, so every search must read it.
        qs = qs.filter(_text_search_q(q, ["name", "note", "search_text"]))
    schema = FieldSchema.fields_for(Category)
    cols = _column_context(request, columns.category(), custom_fields.column_options(schema),
                           table="category")
    cond, _status, filter_ctx = _schema_filters(
        request, "category", schema, Category.objects.values_list("field_values", flat=True))
    if cond is not None:
        qs = qs.filter(cond)
    qs = _sorted(request, qs, cols)
    page = _paginate(request, qs, "category")
    _attach_cf_cells(page, cols["extra_columns"], lambda _o: schema)

    ctx = {"page_obj": page, "q": q,
           "bar": _info_bar(request, _category_bar(qs), Category.objects.count(),
                            page.paginator.count),
           **cols, **filter_ctx, **_section("category"),
           **_import_button(request, "category")}
    return render(request, "inventory/_category_table.html" if request.htmx else "inventory/category_list.html", ctx)


@login_required
def category_create(request):
    form = CategoryForm(request.POST or None, request.FILES or None,
                        initial=_duplicate_initial(request, Category, ["note"]))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.name})
        return _hx_redirect(request, "inventory:category_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": None, "title": _("New category"),
         **_section("category")},
    )


@login_required
def category_edit(request, pk):
    obj = get_object_or_404(Category, pk=pk)
    form = CategoryForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": obj, "title": _("Edit category"),
         **_entity_page(obj, "edit"), "next": _next_url(request)},
    )


@login_required
@require_POST
def category_delete(request, pk):
    obj = get_object_or_404(Category, pk=pk)
    refused = _reject_reference_delete(request, obj, "inventory:category_list")
    if refused:
        return refused
    name = obj.name  # read before the row goes
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:category_list")


# ---------------------------------------------------------------------------
# Partners
# ---------------------------------------------------------------------------

# Each key is a role and also its Role pill's class, state-<key>.
def _partner_status_options():
    return [{"key": k, "label": label, "group": _("Role"), "q": Q(role=k)}
            for k, label in Partner.Role.choices]


def _partner_bar(rows):
    R = Partner.Role
    return _keyed_bar(rows, _("Partners"), _partner_status_options(),
                      [((R.SUPPLIER,), _("Suppliers only")), ((R.MANUFACTURER,), _("Manufacturers only")),
                       ((R.BOTH,), _("Suppliers & Manufacturers"))])


@login_required
def partner_list(request):
    _recall(request, "partner")
    q = (request.GET.get("q") or "").strip()
    qs = Partner.objects.select_related("created_by", "updated_by").annotate(
        in_use=_in_use_annotation(Partner))
    if q:
        # search_text holds the custom-field values, so every search must read it.
        qs = qs.filter(_text_search_q(q, ["name", "note", "search_text"]))
    schema = FieldSchema.fields_for(Partner)
    cols = _column_context(request, columns.partner(), custom_fields.column_options(schema),
                           table="partner")
    options = _partner_status_options()
    cond, status_cond, filter_ctx = _schema_filters(
        request, "partner", schema, Partner.objects.values_list("field_values", flat=True),
        status=options)
    if cond is not None:
        qs = qs.filter(cond)
    counted = qs
    if status_cond is not None:
        qs = qs.filter(status_cond)
    page = _paginate(request, _sorted(request, qs, cols), "partner")
    _attach_cf_cells(page, cols["extra_columns"], lambda _o: schema)

    ctx = {"page_obj": page, "q": q,
           "bar": _info_bar(request, _partner_bar(counted), Partner.objects.count(),
                            page.paginator.count, options),
           "status_options": options,
           **cols, **filter_ctx, **_section("partner"),
           **_import_button(request, "partner")}
    return render(request, "inventory/_partner_table.html" if request.htmx else "inventory/partner_list.html", ctx)


@login_required
def partner_create(request):
    form = PartnerForm(request.POST or None, request.FILES or None,
                       initial=_duplicate_initial(request, Partner, ["role", "note"]))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.name})
        return _hx_redirect(request, "inventory:partner_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": None, "title": _("New partner"),
         **_section("partner")},
    )


@login_required
def partner_edit(request, pk):
    obj = get_object_or_404(Partner, pk=pk)
    form = PartnerForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": obj, "title": _("Edit partner"),
         **_entity_page(obj, "edit"), "next": _next_url(request)},
    )


@login_required
@require_POST
def partner_delete(request, pk):
    obj = get_object_or_404(Partner, pk=pk)
    refused = _reject_reference_delete(request, obj, "inventory:partner_list")
    if refused:
        return refused
    name = obj.name  # read before the row goes
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:partner_list")


# ---------------------------------------------------------------------------
# Locations
# ---------------------------------------------------------------------------

# Each key is also its Warehouse pill's class, state-<key>.
def _location_status_options():
    group = _("Warehouse")
    return [{"key": "warehouse", "label": _("Yes"), "group": group, "q": Q(warehouse=True)},
            {"key": "non_warehouse", "label": _("No"), "group": group, "q": Q(warehouse=False)}]


def _location_bar(rows):
    return _keyed_bar(rows, _("Locations"), _location_status_options(), [(("warehouse",), _("Warehouse"))])


@login_required
def location_list(request):
    _recall(request, "location")
    q = (request.GET.get("q") or "").strip()
    qs = Location.objects.select_related("created_by", "updated_by").annotate(
        in_use=_in_use_annotation(Location))
    if q:
        # Coordinates stay unsearchable: their digits would match ids and quantities everywhere.
        qs = qs.filter(_text_search_q(q, ["name", "address", "note", "search_text"]))
    schema = FieldSchema.fields_for(Location)
    cols = _column_context(request, columns.location(), custom_fields.column_options(schema),
                           table="location")
    options = _location_status_options()
    cond, status_cond, filter_ctx = _schema_filters(
        request, "location", schema, Location.objects.values_list("field_values", flat=True),
        status=options)
    if cond is not None:
        qs = qs.filter(cond)
    counted = qs
    if status_cond is not None:
        qs = qs.filter(status_cond)
    page = _paginate(request, _sorted(request, qs, cols), "location")
    _attach_cf_cells(page, cols["extra_columns"], lambda _o: schema)
    for loc in page:
        loc.map_off = not _mappable(loc)

    # The Stock and Map buttons need no permission, so their URLs are built in the template, not stamped per row.
    ctx = {"page_obj": page,
        "q": q,
        "bar": _info_bar(request, _location_bar(counted), Location.objects.count(),
                         page.paginator.count, options),
        "status_options": options,
        "default_location_id": SystemSettings.load().default_item_location_id,
        "maps": SystemSettings.load().location_maps_enabled,
        **_import_button(request, "location"),
        **cols, **filter_ctx, **_section("location")}
    return render(request, "inventory/_location_table.html" if request.htmx else "inventory/location_list.html", ctx)


@login_required
def location_create(request):
    form = LocationForm(request.POST or None, request.FILES or None,
                        initial=_duplicate_initial(request, Location,
                                                   ["warehouse", "address", "latitude", "longitude", "note"]))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.name})
        return _hx_redirect(request, "inventory:location_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": None, "title": _("New location"),
         **_section("location")},
    )


@login_required
def location_edit(request, pk):
    obj = get_object_or_404(Location, pk=pk)
    form = LocationForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": obj, "title": _("Edit location"),
         **_entity_page(obj, "edit"), "next": _next_url(request)},
    )


@login_required
@require_POST
def location_delete(request, pk):
    obj = get_object_or_404(Location, pk=pk)
    if SystemSettings.load().default_item_location_id == obj.pk:
        fail(request, _("Cannot delete the default location"))
        return _hx_redirect(request, "inventory:location_list")
    refused = _reject_reference_delete(request, obj, "inventory:location_list")
    if refused:
        return refused
    name = obj.name  # read before the row goes
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:location_list")


# ---------------------------------------------------------------------------
# Stock and Map tabs
# ---------------------------------------------------------------------------

# False greys the Map tab and button: _map_point would have nothing to place.
def _mappable(loc):
    if loc.latitude is not None and loc.longitude is not None:
        return True
    return bool((loc.address or "").strip()) and geocoding.enabled()


# Coordinates win when both are filled. Nothing the geocoder returns is saved.
def _map_point(loc):
    latitude, longitude = loc.latitude, loc.longitude
    address = (loc.address or "").strip()

    if latitude is not None and longitude is not None:
        if not address:
            # Cosmetic only: the pin is already placed, so a failure here costs one line of text.
            address = geocoding.reverse(latitude, longitude) or ""
        return {"latitude": float(latitude), "longitude": float(longitude), "address": address,
                "source": "point"}

    status, found = geocoding.forward(address)
    if status is None:
        return None
    if status != geocoding.FOUND:
        return {"address": address, "problem": status}
    return {"latitude": found[0], "longitude": found[1], "address": address, "source": "address"}


# Each key is a row's kind, as _stock_rows sets it.
def _stock_options():
    kind = _("Type")
    return [{"key": "individual", "label": _("Individual item"), "icon": "item", "group": kind},
            {"key": "lot", "label": _("Lot item"), "icon": "lot", "group": kind},
            {"key": "assembly", "label": _("Assembly"), "icon": "assembly", "group": kind}]


# Resolved placement, not the one-hop rule: a member item is listed as well as its assembly.
def _stock_rows(location, q, user):
    # Security: Locations View alone must not list rows of an area the user cannot open.
    items = Item.objects.all() if user.can_view("items") else Item.objects.none()
    own = (items.filter(assigned_location=location, assembly__isnull=True)
           .select_related("blueprint", "blueprint__category", "customer", "assigned_location",
                           "assigned_user", "created_by", "updated_by"))
    inside = (items.filter(assembly__assigned_location=location)
              .select_related("blueprint", "blueprint__category", "customer", "assembly",
                              "assembly__customer", "assembly__assigned_location",
                              "assembly__assigned_user", "created_by", "updated_by"))
    assemblies = (Assembly.objects.filter(assigned_location=location)
                  if user.can_view("assemblies") else Assembly.objects.none())
    assemblies = assemblies.select_related("blueprint", "customer", "assigned_location", "assigned_user",
                                           "created_by", "updated_by")
    if q:
        own = own.filter(_item_search_q(q))
        inside = inside.filter(_item_search_q(q))
        assemblies = assemblies.filter(_assembly_search_q(q))

    own, inside, assemblies = _with_assigned(own), _with_assigned(inside), _with_assigned(assemblies)
    rows = []
    for item in list(own) + list(inside):
        lot = not item.is_individual
        rows.append({
            "obj": item, "kind": "lot" if lot else "individual",
            "icon": item.blueprint.kind_icon, "icon_tip": item.blueprint.kind_label,
            "blueprint": item.blueprint,
            "blueprint_url": reverse("inventory:item_blueprint_preview", args=[item.blueprint_id]),
            "assembly": item.assembly if item.assembly_id else None,

            # EFFECTIVE: a member's own customer is NULL by the inheritance rule.
            "customer": item.effective_customer,
            "in_assembly": _in_assembly(item),
            "assigned": _assigned_hop(item),
            "category": item.blueprint.category,
            "quantity": item.quantity if lot else None,
            "preview_url": reverse("inventory:item_preview", args=[item.pk]),
        })
    for assembly in assemblies:
        rows.append({
            "obj": assembly, "kind": "assembly", "icon": "icons/lucide/assembly.html", "icon_tip": _("Assembly"),
            "blueprint": assembly.blueprint,
            "blueprint_url": reverse("inventory:assembly_blueprint_preview",
                                     args=[assembly.blueprint_id]),
            "assembly": None,
            "customer": assembly.customer,
            "in_assembly": None,
            "assigned": _assigned_hop(assembly),
            "category": None,
            "quantity": None,
            "preview_url": reverse("inventory:assembly_preview", args=[assembly.pk]),
        })

    # Ids are per type, so kind breaks a tie, or a paginated list repeats rows.
    rows.sort(key=lambda r: (r["obj"].created_at, r["kind"], r["obj"].pk), reverse=True)
    return rows


@login_required
def location_stock(request, pk):
    loc = get_object_or_404(Location, pk=pk)
    _recall(request, "location_stock")
    q = (request.GET.get("q") or "").strip()
    options = _stock_options()
    keys = [o["key"] for o in options]
    checked = set(_checked(request, "states", keys, _defaults(options), "location_stock"))
    rows = [r for r in _stock_rows(loc, q, request.user) if r["kind"] in checked]

    # The param stays "cols": _pager.html hardcodes [name='cols'] in its search box's hx-include.
    cols = _column_context(request, columns.location_stock(), table="location_stock")

    # Every date group, not just the first: the second would filter nothing.
    filters = _row_filters(request, dates=_assigned_dates())
    for group in filters["dates"]:
        field = group["field"]
        if group["from"]:
            lo = datetime.date.fromisoformat(group["from"])
            rows = [r for r in rows if getattr(r["obj"], field) is not None
                    and timezone.localtime(getattr(r["obj"], field)).date() >= lo]
        if group["to"]:
            hi = datetime.date.fromisoformat(group["to"])
            rows = [r for r in rows if getattr(r["obj"], field) is not None
                    and timezone.localtime(getattr(r["obj"], field)).date() <= hi]

    rows_url = reverse("inventory:location_stock", args=[loc.pk])
    text = columns.text_key
    rows = _sorted(request, rows, cols, python_keys={
        "id": lambda r: r["obj"].pk,
        "name": lambda r: text(r["obj"].display_name),
        "quantity": lambda r: r["quantity"],
        "blueprint": lambda r: text(r["blueprint"].name),
        "category": lambda r: text(r["category"] and r["category"].name),
        "customer": lambda r: text(r["customer"] and r["customer"].name),
        "assembly": lambda r: text(r["in_assembly"] and r["in_assembly"].display_name),
        "assigned": lambda r: _place_key(**(r["assigned"] or {})),
        "assigned_on": lambda r: r["obj"].assigned_at,
        "assigned_by": lambda r: text(r["obj"].assigned_by_email),
        "created": lambda r: r["obj"].created_at,
        "created_by": lambda r: text(r["obj"].created_by and r["obj"].created_by.email),
        "updated": lambda r: r["obj"].updated_at,
        "updated_by": lambda r: text(r["obj"].updated_by and r["obj"].updated_by.email),
    }, default="-created", base=rows_url, target="#location-stock-rows",
        include="[name=q],[name=cols],[name=states],.sf-status-initial .filter-input")
    page = _paginate(request, rows, "location_stock")

    ctx = {"page_obj": page, "q": q, "rows_url": rows_url, "status_options": options,
           "status_initial": {k: (k in checked) for k in keys}, **cols, **_filter_ctx(filters)}
    if request.htmx:
        return render(request, "inventory/_location_stock_rows.html", ctx)
    ctx.update({"obj": loc, **_entity_page(loc, "stock")})
    return render(request, "inventory/location_stock.html", ctx)


@login_required
def location_map(request, pk):
    loc = get_object_or_404(Location, pk=pk)
    if not (SystemSettings.load().location_maps_enabled and _mappable(loc)):
        raise Http404("nothing to place on a map")
    if request.GET.get("retry"):
        geocoding.forget(loc.address)
        return redirect("inventory:location_map", pk=loc.pk)
    ctx = {"obj": loc, **_entity_page(loc, "map")}
    point = _map_point(loc)
    if point.get("problem"):
        ctx["no_pin"] = point
    else:
        ctx.update({
            "point": point,
            "map_config": {
                "latitude": point["latitude"], "longitude": point["longitude"],
                "tiles": settings.MAP_TILES,
                "tileUrl": settings.MAP_TILE_URL,
                "attribution": settings.MAP_TILE_ATTRIBUTION,

                # Without this every tile comes back 403 from OSM.
                "referrerPolicy": settings.MAP_TILE_REFERRER_POLICY,
                "title": loc.name,
            },
        })
    return render(request, "inventory/location_map.html", ctx)


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

def _customer_bar(rows):
    return [_fact(_("Customers"), rows.count())]


@login_required
def customer_list(request):
    _recall(request, "customer")
    q = (request.GET.get("q") or "").strip()
    qs = Customer.objects.select_related("created_by", "updated_by").annotate(
        in_use=_in_use_annotation(Customer))
    if q:
        # search_text holds the custom-field values, so every search must read it.
        qs = qs.filter(_text_search_q(q, ["name", "note", "search_text"]))
    schema = FieldSchema.fields_for(Customer)
    cols = _column_context(request, columns.customer(), custom_fields.column_options(schema),
                           table="customer")
    cond, _status, filter_ctx = _schema_filters(
        request, "customer", schema, Customer.objects.values_list("field_values", flat=True))
    if cond is not None:
        qs = qs.filter(cond)
    qs = _sorted(request, qs, cols)
    page = _paginate(request, qs, "customer")
    _attach_cf_cells(page, cols["extra_columns"], lambda _o: schema)

    ctx = {"page_obj": page, "q": q,
           "bar": _info_bar(request, _customer_bar(qs), Customer.objects.count(),
                            page.paginator.count),
           **cols, **filter_ctx, **_section("customer"),
           **_import_button(request, "customer")}
    return render(request, "inventory/_customer_table.html" if request.htmx else "inventory/customer_list.html", ctx)


@login_required
def customer_create(request):
    form = CustomerForm(request.POST or None, request.FILES or None,
                        initial=_duplicate_initial(request, Customer, ["note"]))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.name})
        return _hx_redirect(request, "inventory:customer_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": None, "title": _("New customer"),
         **_section("customer")},
    )


@login_required
def customer_edit(request, pk):
    obj = get_object_or_404(Customer, pk=pk)
    form = CustomerForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(
        request,
        "inventory/entity_form.html",
        {"form": form, "instance": obj, "title": _("Edit customer"),
         **_entity_page(obj, "edit"), "next": _next_url(request)},
    )


@login_required
@require_POST
def customer_delete(request, pk):
    obj = get_object_or_404(Customer, pk=pk)
    refused = _reject_reference_delete(request, obj, "inventory:customer_list")
    if refused:
        return refused
    name = obj.name  # read before the row goes
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:customer_list")


# ---------------------------------------------------------------------------
# Assemblies
# ---------------------------------------------------------------------------

# Every clause spells out assigned_location__isnull, for the reason _item_place_q gives.
def _assembly_place_q():
    return {
        "warehouse": Q(assigned_location__isnull=False, assigned_location__warehouse=True),
        "location": Q(assigned_location__isnull=False, assigned_location__warehouse=False),
        "user": Q(assigned_location__isnull=True, assigned_user__isnull=False),
    }


def _assembly_status_options():
    status = _("Status")
    return ([{"key": k, "label": label, "group": status, "q": Q(status=k)}
             for k, label in _assembly_state_labels().items()]
            + _placement_options(_assembly_place_q()) + _overdue_options())


def _assembly_bar(rows, builds):
    options = _assembly_status_options()
    at = _assembly_place_q()
    placed = [("warehouse", _("Warehouse location")), ("location", _("Other location")),
              ("user", _("User"))]
    n = rows.aggregate(count=Count("pk"), overdue=Count("pk", filter=_overdue_q()),
                       **{k: Count("pk", filter=at[k]) for k, _label in placed})
    keys = Counter(builds[pk].key for pk in rows.values_list("pk", flat=True))
    return [_fact(_("Assemblies"), n["count"]),
            *[_fact(label, n[k], options=options, keys=[k]) for k, label in placed],
            _fact(_("Overdue"), n["overdue"], options=options, keys=["overdue"]),
            *[_fact(label, keys[k], options=options, keys=[k])
              for k, label in _assembly_state_labels().items()]]


@login_required
def assembly_list(request):
    _recall(request, "assembly")
    q = (request.GET.get("q") or "").strip()
    assemblies = _with_assigned(
        Assembly.objects.select_related("blueprint", "customer", "manufacturer", "assigned_location",
                                        "assigned_user", "created_by", "updated_by")
        .annotate(
            # output_field because CharField and EmailField are mixed.
            sort_assigned=Coalesce("assigned_location__name", "assigned_user__email",
                                   output_field=TextField()),
        )
    )
    state_labels = _assembly_state_labels()
    if q:
        # The search joins are all FK, so no distinct.
        ql = q.lower()
        cond = _assembly_search_q(q) | Q(status__in=[k for k, lbl in state_labels.items()
                                                     if ql in str(lbl).lower()])
        assemblies = assemblies.filter(cond)
    all_keys = list(state_labels.keys())
    options = _assembly_status_options()
    bps = list(AssemblyBlueprint.objects.values_list("name", "custom_fields"))
    bp_schemas = [s for _n, s in bps]
    cf_keys, checked, cf_groups, cf_ctx, cf_owners = _cf_field_context(
        request, "assembly", bps, options, Assembly.objects.values_list("field_values", flat=True))
    cf_cond = _cf_filter_condition(cf_groups, checked, "blueprint__custom_fields")
    if cf_cond is not None:
        assemblies = assemblies.filter(cf_cond)
    filters = _row_filters(request, dates=_assigned_dates())
    if filters["condition"] is not None:
        assemblies = assemblies.filter(filters["condition"])

    # Before the Show filter, which the bar counts without.
    counted = assemblies
    builds = _assembly_states(assemblies)
    narrow = _narrowing(options, checked)
    if narrow is not None:
        assemblies = assemblies.filter(narrow)

    # The union over every blueprint, so a tick survives dropping a field and adding it back.
    cols = _column_context(request, columns.assembly(),
                           custom_fields.merge_column_options(bp_schemas),
                           table="assembly", custom_keys=cf_keys, owners=cf_owners)

    # Status ranks by build progression, not by label, which would reorder in another language.
    state_rank = {k: i for i, k in enumerate(all_keys)}
    assemblies = _sorted(request, assemblies, cols, python_keys={
        "status": lambda a: state_rank.get(builds[a.pk].key, len(all_keys)),
        "progress": lambda a: _assembly_progress_key(builds[a.pk]),
    })
    page_obj = _paginate(request, assemblies, "assembly")
    for a in page_obj:
        b = builds[a.pk]
        a.state_key, a.build_done, a.build_total = b.key, b.done, b.total
        a.state_label = state_labels[a.state_key]
        a.assigned = _assigned_hop(a)
        a.place_state = _place_state(a.assigned)
        a.due_state = _due_state(a)
    _attach_cf_cells(page_obj, cols["extra_columns"], lambda a: a.blueprint.custom_fields or [])
    ctx = {
        "page_obj": page_obj,
        "bar": _info_bar(request, _assembly_bar(counted, builds), Assembly.objects.count(),
                         page_obj.paginator.count, options),
        "q": q,
        "locations": choices.ordered(Location.objects.all()),
        "users": choices.ordered(get_user_model().objects.filter(is_active=True)),
        "default_location_id": SystemSettings.load().default_item_location_id,
        "status_options": options,
        **cf_ctx,
        **cols,
        **_filter_ctx(filters),
        **_section("assembly"),
        **_list_tabs(request, "assembly", "rows"),
        **_import_button(request, "assembly"),
    }
    return render(request, "inventory/_assembly_table.html" if request.htmx else "inventory/assembly_list.html", ctx)


@login_required
def assembly_create(request):
    if request.method == "POST":
        src = Assembly.objects.filter(pk=request.POST.get("copy_from")).first()
        copy_contents = request.POST.get("copy_contents") == "1" and src is not None

        # A file input posts nothing, so initial is what keeps the source's picture on an untouched picker.
        form = AssemblyForm(request.POST, request.FILES, lock_blueprint=src is not None,
                            initial=({"blueprint": src.blueprint_id, **_copy_image_initial(src)}
                                     if src else None))
        if not form.is_valid():
            fail(request, _("Check the form"))
            return render(request, "inventory/assembly_form.html",
                          _assembly_create_ctx(request, form, src, copy_contents))

        # Capped below items' 500: each build can create many items in one request.
        n = _batch_count(request, cap=100)
        if src is not None:
            fill, tree = copy_contents, _assembly_contents(src)
            nothing_inside = _content_count(tree) == 0
        else:
            fill = request.POST.get("fill_contents") == "1"
            tree = _blueprint_requirements(form.cleaned_data["blueprint"])
            nothing_inside = _blueprint_requires_nothing(tree)
            if not nothing_inside and request.POST.get("confirm_contents") != "1":
                return render(request, "inventory/assembly_form.html",
                              _assembly_create_ctx(request, form, src, copy_contents, bp_tree=tree,
                                                   confirm=True, n=n))

        # Security: filling creates items, so it takes Items as well, as the greyed switch says.
        if fill and not nothing_inside and not request.user.can_edit("items"):
            return perms.refuse(request, perms.Level.EDIT)
        if fill and not nothing_inside:
            # Quantity stock is shared and never minted, so N builds need N times the stock.
            shortfalls, short_ids = (_copy_shortfalls(tree, times=n) if src is not None
                                     else _blueprint_shortfalls(tree, times=n))
            if shortfalls:
                fail(request, _("Not enough stock"))
                return render(request, "inventory/assembly_form.html",
                              _assembly_create_ctx(request, form, src, copy_contents,
                                                   shortfalls=shortfalls, short_ids=short_ids,
                                                   bp_tree=None if src is not None else tree, n=n))
        base = form.save(commit=False)

        # Unique values are scoped to the SAME blueprint, as on the edit form.
        cf_values, cf_error = custom_fields.parse_values(
            base.blueprint.custom_fields or [], request.POST.get("field_values_json"),
            dup_check=lambda key, val: Assembly.objects.filter(
                blueprint=base.blueprint, **{"field_values__%s__iexact" % key: val}).exists())
        if not cf_error and n > 1:
            cf_error = custom_fields.batch_clash(base.blueprint.custom_fields, cf_values)
        if cf_error:
            fail(request, cf_error)
            return render(request, "inventory/assembly_form.html",
                          _assembly_create_ctx(request, form, src, copy_contents, n=n))
        if n > 1:
            # Names are unique, so N rows cannot share one: each is generated.
            base.name = ""
        base.field_values = cf_values

        # An emptied picker must switch off the blueprint-picture inheritance, on rows 2..N too.
        adopt = not request.POST.get("image-clear")
        base.save(adopt_blueprint_image=adopt)
        _log_created(base)
        made = [base]
        for _i in range(n - 1):
            extra = Assembly(blueprint=base.blueprint, customer=base.customer,
                             manufacturer=base.manufacturer,
                             assigned_location=base.assigned_location,
                             assigned_user=base.assigned_user, due_date=base.due_date, note=base.note,
                             image=base.image, field_values=dict(cf_values))
            extra.save(adopt_blueprint_image=adopt)
            _log_created(extra)
            made.append(extra)
        if fill and not nothing_inside:
            for a in made:
                if src is not None:
                    _copy_contents_into(src, a)
                else:
                    _fill_from_blueprint(a, tree)
        if len(made) > 1:
            ok(request, ngettext("%(n)d assembly created", "%(n)d assemblies created", len(made))
               % {"n": len(made)})
            return _hx_redirect(request, "inventory:assembly_list")
        ok(request, _("%(name)s created") % {"name": base.display_name})
        return _hx_redirect(request, "inventory:assembly_preview", pk=base.pk)

    src = Assembly.objects.filter(pk=request.GET.get("copy")).first()
    copy_contents = request.GET.get("contents") == "1" and src is not None
    initial = {}
    if src is not None:
        # A generated name is left blank, so the copy is generated its own.
        initial = {"blueprint": src.blueprint_id,
                   "name": "" if src.name_is_generated else _copy_name(Assembly, src.name),
                   "image": src.image or None,
                   "customer": src.customer_id, "manufacturer": src.manufacturer_id,
                   "note": src.note}
        user, loc = src.assigned_user, src.assigned_location
        if user is not None:
            initial["assign_mode"], initial["assigned_user"] = "user", user.pk
        elif loc is not None:
            initial["assign_mode"], initial["assigned_location"] = "location", loc.pk
    form = AssemblyForm(initial=initial, lock_blueprint=src is not None)
    return render(request, "inventory/assembly_form.html",
                  _assembly_create_ctx(request, form, src, copy_contents))


def _blueprint_fields_json():
    return {
        str(b.pk): {"name": b.name, "fields": b.custom_fields or [],
                    "thumb": custom_images.thumb_url(b.image),
                    "image": custom_images.image_url(b.image)}
        for b in AssemblyBlueprint.objects.all()
    }


# As posted, so a refused save shows the values the user typed.
def _posted_field_values(request):
    try:
        values = json.loads(request.POST.get("field_values_json") or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}
    return values if isinstance(values, dict) else {}


def _assembly_create_ctx(request, form, src, copy_contents, shortfalls=None, short_ids=None,
                         bp_tree=None, confirm=False, n=1):
    ctx = {"form": form, "instance": None, "copy_from": src.pk if src else "",
           "locked_blueprint": src.blueprint if src is not None else None,
           **_section("assembly"),
           "copy_contents": copy_contents, "shortfalls": shortfalls or [],
           "short_ids": short_ids or set(), "bp_tree": bp_tree,
           "confirm_contents": confirm, "batch_n": n,
           "items_off": perms.why_not(request.user, [("items",)], perms.Level.EDIT),
           "field_values_data": (_posted_field_values(request) if request.method == "POST"
                                 else dict(src.field_values or {}) if src is not None else {}),
           "blueprints_json": _blueprint_fields_json()}
    if src is not None and copy_contents:
        ctx.update({"copy_src_name": src.display_name,
                    "copy_items": _content_count(_assembly_contents(src))})
    return ctx


@login_required
def assembly_edit(request, pk):
    obj = get_object_or_404(Assembly, pk=pk)
    build_met = _assembly_build_state(obj)[0]
    form = AssemblyForm(request.POST or None, request.FILES or None, instance=obj,
                        build_met=build_met)
    raw_values = request.POST.get("field_values_json") or "{}"
    field_values = obj.field_values or {}
    if request.method == "POST" and form.is_valid():
        a = form.save(commit=False)

        # Unique values are scoped to the SAME blueprint, matching the item rule.
        values, cf_error = custom_fields.parse_values(
            a.blueprint.custom_fields or [], raw_values,
            dup_check=lambda key, val: Assembly.objects.filter(
                blueprint=a.blueprint, **{"field_values__%s__iexact" % key: val}
            ).exclude(pk=a.pk).exists())
        if not cf_error:
            # Set here, not by the form, so diffed here too, or a custom-field edit logs nothing it can name.
            cf_changed = _custom_value_changes(a.blueprint.custom_fields or [], a.field_values, values)
            a.field_values = values
            a.save()
            state = source(str, a.get_status_display()) if "status" in form.changed_data else None
            _report_edit(request, obj, form, extra=cf_changed, state=state,
                         skip=("status",) if state else None)
            return _hx_redirect(request, _next_url(request) or request.path)
        fail(request, cf_error)
    elif request.method == "POST":
        fail(request, _("Check the form"))
    if request.method == "POST":
        try:
            parsed = json.loads(raw_values)
            field_values = parsed if isinstance(parsed, dict) else {}
        except (json.JSONDecodeError, TypeError):
            field_values = {}
    return render(request, "inventory/assembly_form.html",
                  {"form": form, "instance": obj,
                   "locked_blueprint": obj.blueprint,
                   "field_values_data": field_values,
                   **_entity_page(obj, "edit"), "next": _next_url(request),
                   "blueprints_json": _blueprint_fields_json()})


# ---------------------------------------------------------------------------
# Build state
# ---------------------------------------------------------------------------

def _assembly_members(assembly):
    # Every member's placement and customer is the assembly's own.
    loc, user, cust = assembly.assigned_location, assembly.assigned_user, assembly.customer
    members = [
        {"kind": "item", "token": f"item:{it.id}", "item": it, "child": None, "quantity": None,
         "customer": cust, "location": loc, "user": user, "created": it.created_at}
        for it in assembly.items.select_related("blueprint", "blueprint__category").all()
    ]
    members += [
        {"kind": "placement", "token": f"placement:{p.id}", "item": p.item, "child": None,
         "quantity": p.quantity, "customer": cust, "location": loc, "user": user,
         "created": p.created_at}
        for p in assembly.placements.select_related("item", "item__blueprint").all()
    ]
    members.sort(key=lambda m: (m["created"], m["token"]), reverse=True)
    return members


# order_by() is load-bearing: a model's default ordering would join the GROUP BY and split groups.
def _assembly_have(scope):
    have = defaultdict(Decimal)
    for a, bp, n in (Item.objects.filter(assembly__in=scope).order_by()
                     .values_list("assembly", "blueprint").annotate(n=Count("pk"))):
        have[a, bp] += n
    for a, bp, q in (ItemPlacement.objects.filter(assembly__in=scope).order_by()
                     .values_list("assembly", "item__blueprint").annotate(q=Sum("quantity"))):
        have[a, bp] += q
    return have


def _assembly_checklist(assembly):
    bp = assembly.blueprint
    have = _assembly_have([assembly.pk])
    rows = []
    materials = bp.materials.select_related("item_blueprint", "item_blueprint__category")
    for m in materials:
        got = have.get((assembly.pk, m.item_blueprint_id), Decimal("0"))
        rows.append({
            "name": m.item_blueprint.name, "need": m.qty, "have": got, "material": m,
            "blueprint": m.item_blueprint,
            "unit": "" if m.item_blueprint.is_individual else m.item_blueprint.unit,
            "short": max(m.qty - got, Decimal("0")), "complete": got >= m.qty,
            "url": reverse("inventory:item_blueprint_preview", args=[m.item_blueprint_id]),
        })
    all_complete = bool(rows) and all(r["complete"] for r in rows)
    return rows, all_complete


# Counts materials, not units, or one bulk material would dominate the number.
def _build_progress(rows):
    return sum(1 for r in rows if r["complete"]), len(rows)


_Build = namedtuple("_Build", "key met done total")


# The one place materials are counted against the blueprint, so no two screens can disagree.
def _assembly_states(assemblies):
    if isinstance(assemblies, QuerySet):
        rows = list(assemblies.order_by().values_list("pk", "blueprint_id", "status"))
        scope = assemblies.order_by().values("pk")
    else:
        rows = [(a.pk, a.blueprint_id, a.status) for a in assemblies]
        scope = [r[0] for r in rows]
    have = _assembly_have(scope)
    need = defaultdict(list)
    for bp, item_bp, amount in (BlueprintMaterial.objects.filter(
            assembly_blueprint__in={r[1] for r in rows})
            .values_list("assembly_blueprint", "item_blueprint", "qty")):
        need[bp].append((item_bp, amount))
    out = {}
    for pk, bp, status in rows:
        done = sum(1 for item_bp, amount in need[bp] if have.get((pk, item_bp), 0) >= amount)
        total = len(need[bp])
        out[pk] = _Build(status, total > 0 and done == total, done, total)
    return out


def _assembly_build_state(assembly):
    b = _assembly_states([assembly])[assembly.pk]
    return b.met, b.done, b.total


# None when the blueprint asks for nothing, which columns.order_python sorts last rather than as zero.
def _assembly_progress_key(b):
    return b.done / b.total if b.total else None


def _assembly_state_labels():
    return dict(Assembly.Status.choices)


# ---------------------------------------------------------------------------
# Missing materials
# ---------------------------------------------------------------------------

def _missing_materials(assembly, only=None):
    rows, _complete = _assembly_checklist(assembly)
    return [{"blueprint": r["blueprint"], "name": r["name"], "unit": r["unit"], "short": r["short"],
             "individual": r["blueprint"].is_individual,
             "available": _addable_stock(r["blueprint"])}
            for r in rows if r["short"] > 0 and (only is None or r["blueprint"].pk == only)]


def _posted_pick(request):
    pick = request.POST.get("pick") or ""
    return int(pick) if pick.isdigit() else None


# qty is what the dialog's line promises: stock short of the need only adds what is there.
def _missing_plans(assembly, only=None):
    missing = [{**m, "qty": m["short"]} for m in _missing_materials(assembly, only)]
    stocked = [{**m, "qty": min(m["short"], m["available"])} for m in missing if m["available"] > 0]
    return {"create_plan": missing, "create_n": len(missing),
            "assign_plan": stocked, "assign_n": len(stocked),
            **_warehouse_choice(), **_phone_qr("phone_assign", assembly.pk)}


def _fill_order(blueprint, cfg, last):
    home = Case(When(assigned_location_id=cfg.default_item_location_id, then=Value(0)),
                default=Value(1), output_field=IntegerField())
    return _addable_items(blueprint).order_by(home, last)


def _assign_from_stock(blueprint, assembly, n):
    items = list(_fill_order(blueprint, SystemSettings.load(), "pk")[:n])
    for it in items:
        _join_assembly(it, assembly)
    return len(items)


# Committed from the location's lot, so a build never grows a lot row of its own. Its on-hand is untouched.
def _create_lot_stock(blueprint, assembly, units, location=None):
    location = location or _invoice_default_location(warehouse_only=True)
    lot = _default_lot(blueprint, location)
    if lot is None:
        lot = Item.objects.create(blueprint=blueprint, quantity=Decimal("0"), assigned_location=location)
        _log_created(lot, "created_for", target=assembly, a=assembly.display_name)
    pile = lot.placements.filter(assembly=assembly).first() or ItemPlacement(
        item=lot, quantity=Decimal("0"), assembly=assembly
    )
    pile.quantity += units
    pile.save()
    log_activity(lot, Verb.EDITED, "committed_new", target=assembly,
                 n=plain_qty(units), unit=blueprint.unit, a=assembly.display_name)
    log_activity(assembly, Verb.EDITED, "stock_in", target=lot,
                 n=plain_qty(units), unit=blueprint.unit, m=lot.display_name)


# Never mints stock: returns what was actually committed, less than units when the pool is short.
def _commit_quantity_from_pool(blueprint, assembly, units):
    sources = _fill_order(blueprint, SystemSettings.load(), "-quantity")
    committed, remaining = Decimal("0"), units
    for it in sources:
        if remaining <= 0:
            break
        take = min(it.quantity or Decimal("0"), remaining)
        if take <= 0:
            continue
        _commit_to_assembly(it, assembly, take)
        committed += take
        remaining -= take
    return committed


def _create_member(blueprint, assembly, origin=None):
    it = Item(blueprint=blueprint, assembly=assembly, origin_location=origin)
    it.save()
    _log_created(it, "created_for", target=assembly, a=assembly.display_name)
    log_activity(assembly, Verb.EDITED, "component_added", target=it, m=it.display_name)


def _warehouse_choice():
    default = _invoice_default_location(warehouse_only=True)
    return {"warehouse_locations": choices.ordered(Location.objects.filter(warehouse=True)),
            "warehouse_default_id": default.pk if default else None}


# None when the posted location is gone or no longer a warehouse; the default when none was posted.
def _posted_warehouse(request):
    raw = request.POST.get("warehouse_location") or ""
    if not raw:
        return _invoice_default_location(warehouse_only=True)
    return Location.objects.filter(pk=raw, warehouse=True).first() if raw.isdigit() else None


@login_required
@require_POST
def assembly_create_missing(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    missing = _missing_materials(assembly, _posted_pick(request))
    if not missing:
        fail(request, _("Nothing missing"))
        return _assembly_items_back(request, pk)
    location = _posted_warehouse(request)
    if location is None:
        fail(request, _("Choose a warehouse location"))
        return _assembly_items_back(request, pk)
    for m in missing:
        if m["individual"]:
            for _i in range(int(m["short"])):
                _create_member(m["blueprint"], assembly, location)
        else:
            _create_lot_stock(m["blueprint"], assembly, m["short"], location)
    ok(request, ngettext("%(n)d missing part created", "%(n)d missing parts created",
                         len(missing)) % {"n": len(missing)})
    return _assembly_items_back(request, pk)


@login_required
@require_POST
def assembly_assign_from_stock(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    only = _posted_pick(request)
    missing = _missing_materials(assembly, only)
    if not missing:
        fail(request, _("Nothing missing"))
        return _assembly_items_back(request, pk)
    filled = short = 0
    for m in missing:
        if m["individual"]:
            got = _assign_from_stock(m["blueprint"], assembly, int(m["short"]))
        else:
            got = _commit_quantity_from_pool(m["blueprint"], assembly, m["short"])
        if got >= m["short"]:
            filled += 1
        else:
            short += 1
    if filled:
        ok(request, ngettext("%(n)d part added from stock", "%(n)d parts added from stock", filled)
           % {"n": filled})
    if short:
        fail(request, ngettext("%(n)d part short on stock", "%(n)d parts short on stock", short)
             % {"n": short})
    return _assembly_items_back(request, pk)


# ---------------------------------------------------------------------------
# Assembly items tab
# ---------------------------------------------------------------------------

# Free stock as "In stock" counts it, so the Available count, the Add picker and Available to build agree.
def _addable_items(blueprint):
    items = Item.objects.filter(blueprint=blueprint, **_FREE_STOCK)
    if not blueprint.is_individual:
        items = items.filter(quantity__gt=0)
    return items


# Only the materials still short: an item of a complete one would be refused as already complete.
def _addable_missing(checklist):
    items = Item.objects.none()
    for r in checklist:
        if r["short"] > 0:
            items |= _addable_items(r["blueprint"])
    return items


def _addable_stock(blueprint):
    items = _addable_items(blueprint)
    if blueprint.is_individual:
        return Decimal(items.count())
    return items.aggregate(s=Sum("quantity"))["s"] or Decimal("0")


# One stock query per row, so it is called as late as possible.
def _checklist_state(r):
    r["available"] = _addable_stock(r["material"].item_blueprint)
    r["state"] = ("in" if r["complete"]
                  else "ready" if r["available"] >= r["short"] else "short")
    return r["state"]


def _add_quantity_to_assembly(item, assembly, n):
    onhand = item.quantity or Decimal("0")
    if n > onhand:
        return _("Only %(q)s on hand") % {"q": qty(onhand)}
    dest = item.placements.filter(assembly=assembly).first() or ItemPlacement(
        item=item, quantity=Decimal("0"), assembly=assembly
    )
    dest.quantity += n
    dest.save()
    item.quantity = onhand - n
    item.save()
    return None


def _commit_to_assembly(item, assembly, n):
    err = _add_quantity_to_assembly(item, assembly, n)
    if err:
        return err
    log_activity(item, Verb.EDITED, "committed", target=assembly,
                 n=plain_qty(n), unit=item.blueprint.unit, a=assembly.display_name)
    log_activity(assembly, Verb.EDITED, "stock_in", target=item,
                 n=plain_qty(n), unit=item.blueprint.unit, m=item.display_name)
    return None


def _return_pile_from_assembly(pile):
    item = pile.item
    item.quantity = (item.quantity or Decimal("0")) + pile.quantity
    item.save()
    pile.delete()


# The note matches though no column shows it: every search here reads notes.
def _checklist_matches(row, ql):
    bp = row["blueprint"]
    hay = [bp.name, bp.note]
    if bp.category_id:
        hay.append(bp.category.name)
    return any(ql in h.lower() for h in hay if h)


# Notes and custom-field values are searchable though not shown: that is where a serial ends up.
def _member_matches(member, ql):
    it = member["item"]
    hay = [it.display_name, it.blueprint.name, str(it.pk), it.note, it.blueprint.note,
           it.search_text]
    if it.blueprint.category_id:
        hay.append(it.blueprint.category.name)
    if member["customer"]:
        hay.append(member["customer"].name)
    return any(ql in str(h).lower() for h in hay if h)


@login_required
def assembly_items(request, pk):
    assembly = get_object_or_404(
        Assembly.objects.select_related("customer", "assigned_location", "assigned_user"), pk=pk
    )
    _recall(request, "checklist", sort="csort", dates=False)
    _recall(request, "members", search="mq", sort="msort", dates=False)
    q = (request.GET.get("q") or "").strip()
    mq = (request.GET.get("mq") or "").strip()
    ql = q.lower()
    checklist, _complete = _assembly_checklist(assembly)
    rows =[r for r in checklist if _checklist_matches(r, ql)] if q else checklist

    check_size = _page_size(request, "checklist", "csize")

    check_labels = _checklist_state_labels()
    check_checked = set(_checked(request, "cstates", list(check_labels), check_labels, "checklist"))
    check_filtering = check_checked != set(check_labels)
    if check_filtering:
        rows = [r for r in rows if _checklist_state(r) in check_checked]
    cstates_qs = "&cstates=%s" % ",".join(k for k in check_labels if k in check_checked) if check_filtering else ""

    def _available(r):
        if "state" not in r:
            _checklist_state(r)
        return r["available"]

    check_cols = _plain_columns(columns.checklist())
    rows = _sorted(request, rows, check_cols, param="csort", python_keys={
        "id": lambda r: r["blueprint"].pk,
        "item_blueprint": lambda r: columns.text_key(r["name"]),
        "needed": lambda r: r["need"],
        "remaining": lambda r: r["short"],
        "available": _available,
    }, base=request.path, target="#checklist-region", extra="frag=checklist%s" % cstates_qs,
        include="[name=q]")
    check_page = _page(request, rows, check_size, "cpage")

    # ?pick= reopens the picker after the plain POST and redirect that adding an item is.
    picked = ItemBlueprint.objects.filter(pk=request.GET.get("pick") or 0).first()
    for r in check_page:
        if "state" not in r:
            _checklist_state(r)
        r["picked"] = picked is not None and r["material"].item_blueprint_id == picked.pk
    check_ctx = {"assembly": assembly, "q": q,
                 "check_columns": check_cols["columns"], "check_sort": check_cols["sort"],

                 # No link names a size: a stale URL would save its size back. Only the selector sends one.
                 "check_extra_qs": "frag=checklist%s" % cstates_qs,
                 "check_filter_qs": "frag=checklist%s" % cstates_qs,

                 # Never a bare status_options: the pager renders a dropdown for it, in both tables.
                 "check_status_options": [{"key": k, "label": v, "group": _("Remaining")}
                                          for k, v in check_labels.items()],
                 "check_status_initial": {k: (k in check_checked) for k in check_labels},
                 "cstates": ",".join(k for k in check_labels if k in check_checked) if check_filtering else "",
                 "check_page": check_page}
    if request.htmx and request.GET.get("frag") == "checklist":
        return render(request, "inventory/_assembly_checklist_table.html", check_ctx)

    member_options = _member_state_options()
    member_keys = [o["key"] for o in member_options]
    member_checked = set(_checked(request, "mstates", member_keys, member_keys, "members"))
    member_filtering = member_checked != set(member_keys)

    members = _assembly_members(assembly)
    has_labels = any(m["kind"] != "placement" for m in members)
    listed = {r["material"].item_blueprint_id for r in checklist}
    for m in members:
        m["fit"] = "on_blueprint" if m["item"].blueprint_id in listed else "off_blueprint"
    if mq:
        members = [m for m in members if _member_matches(m, mq.lower())]
    if member_filtering:
        members = [m for m in members
                   if _member_kind_key(m) in member_checked and m["fit"] in member_checked]

    # Omitted when nothing is hidden: an empty "mstates=" is a real answer, "hide everything".
    member_csv = ",".join(k for k in member_keys if k in member_checked) if member_filtering else ""
    member_extra_qs = "frag=members%s" % (("&mstates=%s" % member_csv) if member_filtering else "")
    member_cols = _plain_columns(columns.members())
    text = columns.text_key
    members = _sorted(request, members, member_cols, param="msort", python_keys={
        "id": lambda m: m["item"].pk,
        "item": lambda m: text(m["item"].display_name),
        "quantity": lambda m: m["quantity"],
        "item_blueprint": lambda m: text(m["item"].blueprint.name),
        "category": lambda m: text(m["item"].blueprint.category
                                   and m["item"].blueprint.category.name),
        "customer": lambda m: text(m["customer"] and m["customer"].name),
        "assigned": lambda m: _place_key(m["location"], m["user"]),
        "fit": lambda m: m["fit"] == "on_blueprint",
    }, base=request.path, target="#table-region", extra=member_extra_qs, include="[name=mq]")

    # msize, not csize: two tables sharing a size param resize each other.
    both = {**check_ctx, **member_cols,
            "page_obj": _paginate(request, members, "members", size_param="msize"), "mq": mq,
            "member_status_options": member_options,
            "member_status_initial": {k: (k in member_checked) for k in member_keys},
            "member_extra_qs": member_extra_qs,
            "mstates": member_csv, "has_labels": has_labels}
    if request.htmx and request.GET.get("frag") == "members":
        return render(request, "inventory/_assembly_members_table.html", both)

    # The member list owns page_obj, so the picker's page is pick_page.
    pick = _pick_ctx(request, assembly, picked)
    pick["pick_page"] = pick.pop("page_obj")
    ctx = {**_entity_page(assembly, "items"),
           **pick,
           **both,
           "items_view": "added" if request.GET.get("view") == "added" else "available"}
    return render(request, "inventory/assembly_items.html", ctx)


@login_required
def assembly_labels(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    return _label_modal(request, _item_tokens(Item.objects.filter(
        assembly=assembly, blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL).order_by("pk")))


# ---------------------------------------------------------------------------
# Adding and removing
# ---------------------------------------------------------------------------

@login_required
def assembly_add_candidates(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    blueprint = ItemBlueprint.objects.filter(pk=request.GET.get("blueprint") or 0).first()
    return render(request, "inventory/_assembly_add_results.html",
                  _pick_ctx(request, assembly, blueprint))


def _pick_ctx(request, assembly, blueprint):
    q = (request.GET.get("pq") or "").strip()
    checklist, _complete = _assembly_checklist(assembly)
    short = {r["blueprint"].pk: r["short"] for r in checklist}
    plans = _missing_plans(assembly, blueprint.pk if blueprint else None)
    if blueprint is not None:
        items = _addable_items(blueprint)
    else:
        items = _addable_missing(checklist)
    items = items.select_related(
        "blueprint", "blueprint__category", "customer", "assigned_location", "assigned_user")
    if q:
        # No distinct: _item_search_q follows forward FKs only, so it cannot fan a row out.
        items = items.filter(_item_search_q(q))
    items = items.annotate(sort_assigned=_sort_assigned())
    pick_extra = f"blueprint={blueprint.pk}" if blueprint else ""
    cols = _plain_columns(columns.stock_pick())
    items = _sorted(request, items, cols, param="psort",
                    base=reverse("inventory:assembly_add_candidates", args=[assembly.pk]),
                    target="#add-results", extra=pick_extra, include="[name=pq]")
    page = _paginate(request, items, "candidates", param="ppage", size_param="psize")
    results = []
    for it in page.object_list:
        free = None if it.is_individual else (it.quantity or Decimal("0"))

        # plain_qty: a number input takes no comma.
        results.append({"kind": "item", "item": it, "individual": it.is_individual, "free": free,
                        "suggest": None if free is None
                        else plain_qty(min(free, short.get(it.blueprint_id, Decimal("0"))))})
    return {"assembly": assembly, "results": results, "blueprint": blueprint,
            "page_obj": page, "pq": q, "pick_addable": bool(plans["create_plan"]), **plans,
            "items_off": perms.why_not(request.user, [("items",)], perms.Level.EDIT),
            "pick_columns": cols["columns"], "pick_sort": cols["sort"],

            # Every pager needs it, or page 2 is empty; never the search box, which is hx-preserve.
            "pick_extra": pick_extra}


def _material_shortfall(assembly, blueprint):
    rows, _complete = _assembly_checklist(assembly)
    for r in rows:
        if r["material"].item_blueprint_id == blueprint.pk:
            return r["need"], r["have"], r["short"]
    return None


# Tested in the order _addable_items filters.
def _not_addable(item):
    if not (item.assigned_location_id and item.assigned_location.warehouse):
        return _("Not at a warehouse location")
    if item.faulty:
        return _("Marked faulty")
    if item.reserved:
        return _("Reserved")
    if item.retired:
        return _("Retired")
    return _("Nothing on hand")


# A scanned label never went through the picker, so the item is checked against _addable_items here.
def _add_check(assembly, item):
    demand = _material_shortfall(assembly, item.blueprint)
    if demand is None:
        return _("Not on the blueprint"), None
    short = demand[2]
    if short <= 0:
        return _("Already complete"), short
    if item.is_individual and item.assembly_id == assembly.pk:
        return _("Already in this assembly"), short
    if item.is_individual and item.assembly_id is not None:
        return _("In another assembly"), short
    if not _addable_items(item.blueprint).filter(pk=item.pk).exists():
        return _not_addable(item), short
    return None, short


# Each outcome is (refusal, done): one row toasts its own words, several toast two counts.
def _toast_batch(request, outcomes, done_heading, refused_heading):
    if len(outcomes) == 1:
        refusal, done = outcomes[0]
        if refusal:
            fail(request, refusal)
        else:
            ok(request, done)
        return
    done = sum(1 for _r, d in outcomes if d)
    if done:
        ok(request, done_heading(done))
    refused = sum(1 for r, _d in outcomes if r)
    if refused:
        fail(request, refused_heading(refused))


def _picked(request):
    return list(dict.fromkeys(v for v in request.POST.getlist("sel") if v))


def _add_member(assembly, item, raw_amount):
    refusal, short = _add_check(assembly, item)
    if refusal:
        return refusal, None
    if item.is_individual:
        _join_assembly(item, assembly)
        return None, _("%(name)s added") % {"name": item.display_name}

    try:
        n = Decimal((raw_amount or "").strip())
    except InvalidOperation:
        return _("Enter a number"), None
    if n <= 0:
        return _("Enter more than zero"), None
    if item.blueprint.unit not in DECIMAL_UNITS and n != n.to_integral_value():
        return _("Whole numbers only"), None
    if n > short:
        return _("Only %(q)s %(unit)s needed") % {"q": qty(short), "unit": item.blueprint.unit}, None
    err = _commit_to_assembly(item, assembly, n)
    if err:
        return err, None
    return None, _("%(n)s %(unit)s added") % {"n": qty(n), "unit": item.blueprint.unit}


def _join_assembly(item, assembly):
    before = _place(item)
    item.assembly = assembly
    item.origin_location = item.assigned_location
    item.assigned_location = None
    item.assigned_user = None

    # Its own customer too: a member shows the assembly's, so a kept one would be hidden yet count as in use.
    item.customer = None
    item.save()
    log_activity(item, Verb.EDITED, "added_to", target=assembly, a=assembly.display_name)
    log_activity(assembly, Verb.EDITED, "component_added", target=item, m=item.display_name)
    if before is not None:
        log_activity(before, Verb.ASSIGNED, "assigned", target=item, **_assigned_params(item, before, assembly))


# The default stands in for an origin that is gone, deleted or no longer a warehouse.
def _return_location(item):
    loc = item.origin_location
    if loc is not None and loc.deleted_at is None and loc.warehouse:
        return loc
    return SystemSettings.load().default_item_location


# The customer too, or one inherited from the assembly becomes the item's own.
def _leave_assembly(item):
    left = item.assembly
    item.assembly = None
    item.customer = None
    item.assigned_user = None
    item.assigned_location = _return_location(item)
    item.origin_location = None
    item.save()
    log_activity(item.assigned_location, Verb.ASSIGNED, "assigned", target=item,
                 **_assigned_params(item, left, item.assigned_location))
    return item.assigned_location


def _add_to_assembly(request, assembly, item, raw_amount):
    refusal, done = _add_member(assembly, item, raw_amount)
    if refusal:
        fail(request, refusal)
    else:
        ok(request, done)


def _assembly_items_back(request, pk):
    back = reverse("inventory:assembly_items", args=[pk])
    pick = request.POST.get("pick") or ""
    query = {"pick": pick} if pick.isdigit() else {}
    if request.POST.get("view") == "added":
        query["view"] = "added"
    return redirect(back + ("?" + urlencode(query) if query else ""))


@login_required
@require_POST
def assembly_add_item(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    picked = [int(v) for v in _picked(request) if v.isdigit()]
    if not picked:
        fail(request, _("Nothing selected"))
        return _assembly_items_back(request, pk)
    found = Item.objects.select_related("blueprint").in_bulk(picked)
    outcomes = []
    for item_id in picked:
        item = found.get(item_id)
        if item is None:
            outcomes.append((_("Item not found"), None))
            continue
        outcomes.append(_add_member(assembly, item, request.POST.get("amount-%d" % item_id)))
    _toast_batch(request, outcomes,
                 lambda n: ngettext("%(n)d item added", "%(n)d items added", n) % {"n": n},
                 lambda n: ngettext("%(n)d item not added", "%(n)d items not added", n) % {"n": n})
    return _assembly_items_back(request, pk)


def _remove_member(assembly, token):
    kind, _sep, sid = token.partition(":")
    gone = _("Not in this assembly")
    if not sid.isdigit() or kind not in ("item", "placement"):
        return gone, None

    if kind == "item":
        item = assembly.items.filter(pk=int(sid)).first()
        if item is None:
            return gone, None
        _leave_assembly(item)
        log_activity(item, Verb.EDITED, "removed_from", target=assembly,
                     a=assembly.display_name)
        log_activity(assembly, Verb.EDITED, "component_removed", target=item,
                     m=item.display_name)
        return None, _("%(name)s removed") % {"name": item.display_name}

    pile = assembly.placements.select_related("item", "item__blueprint").filter(pk=int(sid)).first()
    if pile is None:
        return gone, None
    member = pile.item
    amt, unit = pile.quantity, pile.item.blueprint.unit
    name = member.display_name
    _return_pile_from_assembly(pile)
    log_activity(member, Verb.EDITED, "stock_returned", target=assembly,
                 n=plain_qty(amt), unit=unit, a=assembly.display_name)
    log_activity(assembly, Verb.EDITED, "stock_out", target=member,
                 n=plain_qty(amt), unit=unit, m=name)
    return None, _("%(name)s removed") % {"name": name}


@login_required
@require_POST
def assembly_remove_item(request, pk):
    assembly = get_object_or_404(Assembly, pk=pk)
    tokens = _picked(request)
    if not tokens:
        fail(request, _("Nothing selected"))
        return _assembly_items_back(request, pk)
    _toast_batch(request, [_remove_member(assembly, t) for t in tokens],
                 lambda n: ngettext("%(n)d item removed", "%(n)d items removed", n) % {"n": n},
                 lambda n: ngettext("%(n)d item not removed", "%(n)d items not removed", n) % {"n": n})
    return _assembly_items_back(request, pk)


# ---------------------------------------------------------------------------
# Item blueprints
# ---------------------------------------------------------------------------

# Every custom-field rule lives in core/custom_fields.py: never add a local copy here.


def _row_errors(form):
    return {field: errors[0] for field, errors in form.errors.items()}


def _parse_suppliers(raw, blueprint):
    try:
        rows = json.loads(raw or "[]")
    except (json.JSONDecodeError, TypeError):
        return None, None
    if not (isinstance(rows, list) and all(
            isinstance(r, dict) and isinstance(r.get("tiers") or [], list)
            and all(isinstance(t, dict) for t in r.get("tiers") or []) for r in rows)):
        return None, None
    out, bad, seen = [], False, set()
    for i, row in enumerate(rows):
        form = SourcingForm({k: "" if row.get(k) is None else row[k]
                             for k in ("supplier", "lead_time_days", "supplier_code")})
        row["errors"] = _row_errors(form)
        if form.is_valid():
            supplier = form.cleaned_data["supplier"]
            if supplier.pk in seen:
                row["errors"]["supplier"] = _("A supplier can only be added once per blueprint.")
            seen.add(supplier.pk)
        tiers, quantities = [], set()

        # The first tier is always at 1, whatever was posted: a price at any amount needs it.
        row["tiers"] = row.get("tiers") or [{}]
        row["tiers"][0]["min_qty"] = 1
        for j, tier in enumerate(row["tiers"]):
            tform = PriceTierForm({k: "" if tier.get(k) is None else tier[k] for k in ("min_qty", "unit_price")},
                                  blueprint=blueprint)
            tier["errors"] = _row_errors(tform)
            if tform.is_valid():
                min_qty = tform.cleaned_data["min_qty"]
                if j and min_qty <= 1:
                    tier["errors"]["min_qty"] = _("Enter a quantity above 1.")
                elif min_qty in quantities:
                    tier["errors"]["min_qty"] = _("This supplier already has a price at this quantity.")
                quantities.add(min_qty)
                tiers.append({"id": tier["id"] if isinstance(tier.get("id"), int) else None,
                              "min_qty": min_qty, "unit_price": tform.cleaned_data["unit_price"]})
            bad = bad or bool(tier["errors"])
        bad = bad or bool(row["errors"])
        if not bad:
            out.append({
                "id": row["id"] if isinstance(row.get("id"), int) else None,
                "supplier": form.cleaned_data["supplier"].pk,

                # Blank is stored as 0 days, never NULL: "arrives immediately" is an answer.
                "lead_time_days": form.cleaned_data["lead_time_days"] or 0,
                "supplier_code": form.cleaned_data["supplier_code"],
                "position": i + 1,
                "tiers": tiers,
            })
    return (None, rows) if bad else (out, None)


def _reconcile_tiers(blueprint_supplier, tiers):
    existing = {t.id: t for t in blueprint_supplier.price_tiers.all()}
    seen = set()
    for t in tiers:
        if t["id"] and t["id"] in existing:
            obj = existing[t["id"]]
            obj.min_qty = t["min_qty"]
            obj.unit_price = t["unit_price"]
            obj.save()
            seen.add(obj.id)
        else:
            PriceTier.objects.create(
                blueprint_supplier=blueprint_supplier, min_qty=t["min_qty"], unit_price=t["unit_price"]
            )
    for tid, obj in existing.items():
        if tid not in seen:
            obj.delete()


def _reconcile_suppliers(blueprint, suppliers):
    existing = {s.id: s for s in blueprint.supplier_options.all()}
    seen = set()
    for s in suppliers:
        if s["id"] and s["id"] in existing:
            option = existing[s["id"]]
            option.supplier_id = s["supplier"]
            option.lead_time_days = s["lead_time_days"]
            option.supplier_code = s["supplier_code"]
            option.position = s["position"]
            option.save()
        else:
            option = BlueprintSupplier.objects.create(
                blueprint=blueprint,
                supplier_id=s["supplier"],
                lead_time_days=s["lead_time_days"],
                supplier_code=s["supplier_code"],
                position=s["position"],
            )
        seen.add(option.id)
        _reconcile_tiers(option, s["tiers"])
    for sid, option in existing.items():
        if sid not in seen:
            option.delete()


def _supplier_rows(blueprint):
    rows = []
    for option in blueprint.supplier_options.select_related("supplier").prefetch_related("price_tiers"):
        rows.append({
            "id": option.id,
            "supplier": option.supplier_id,
            "lead_time_days": option.lead_time_days,
            "supplier_code": option.supplier_code,
            "tiers": [
                # format(..., "f"): a bare normalize() stringifies 1000 as "1E+3".
                {"id": t.id,
                 "min_qty": format(t.min_qty.normalize(), "f"),
                 "unit_price": plain_money(t.unit_price)}
                for t in option.price_tiers.all()
            ],
        })
    return rows


def _supplier_signature(blueprint):
    return sorted(
        (
            option.supplier_id,
            option.lead_time_days,
            option.supplier_code,
            tuple(sorted((t.min_qty, t.unit_price) for t in option.price_tiers.all())),
        )
        for option in blueprint.supplier_options.all()
    )


# Subqueries, because two reverse joins in one aggregate multiply each other's rows.
def _stock_annotations():
    def agg(qs, path, expr):
        return Coalesce(Subquery(qs.filter(**{path: OuterRef("pk")}).order_by().values(path)
                                 .annotate(v=expr).values("v")[:1]),
                        Value(Decimal("0")), output_field=DecimalField())

    free = Item.objects.filter(**_FREE_STOCK)
    live = Item.objects.all()
    placed = ItemPlacement.objects.filter(item__deleted_at__isnull=True)
    individual = Q(tracking=ItemBlueprint.Tracking.INDIVIDUAL)
    return {
        "stock": Case(When(individual, then=agg(free, "blueprint", Count("pk"))),
                      default=agg(free, "blueprint", Sum("quantity")), output_field=DecimalField()),
        "total": Case(When(individual, then=agg(live, "blueprint", Count("pk"))),
                      default=agg(live, "blueprint", Sum("quantity"))
                      + agg(placed, "item__blueprint", Sum("quantity")),
                      output_field=DecimalField()),
    }


def _blueprint_columns_qs():
    return ItemBlueprint.objects.select_related(
        "category", "manufacturer", "created_by", "updated_by"
    ).prefetch_related("supplier_options__supplier").annotate(
        stock=_stock_annotations()["stock"],
        used_by=Coalesce(Subquery(Item.objects.filter(blueprint=OuterRef("pk")).order_by()
                                  .values("blueprint").annotate(n=Count("pk")).values("n")[:1]),
                         Value(0), output_field=IntegerField()),
        field_count=Case(When(custom_fields__isnull=True, then=Value(0)),
                         default=Func(F("custom_fields"), function="jsonb_array_length"),
                         output_field=IntegerField()),

        # The same first row the preferred_supplier property picks, as an expression to sort by.
        sort_supplier=Subquery(BlueprintSupplier.objects.filter(
            blueprint=OuterRef("pk"), deleted_at__isnull=True,
        ).order_by("position").values("supplier__name")[:1]),
    )


# No two boxes of a group overlap, and each In stock key is also its pill's class, state-<key>.
def _item_blueprint_options():
    stock, supplier = _("In stock"), _("Supplier")
    sourced = Q(Exists(BlueprintSupplier.objects.filter(blueprint=OuterRef("pk"))))
    watched = Q(min_stock__isnull=False)
    q = {"in_stock": watched & Q(stock__gt=0, stock__gte=F("min_stock")),
         "below_min": Q(stock__gt=0) & _BELOW_MIN_STOCK,
         "out_of_stock": watched & Q(stock=0),
         "no_min": ~watched}
    return [{**o, "group": stock, "q": q[o["key"]]} for o in _min_options()] + [
        {"key": "supplier", "label": _("Has a supplier"), "group": supplier, "plain": True,
         "q": sourced},
        {"key": "no_supplier", "label": _("No supplier"), "group": supplier, "plain": True,
         "q": ~sourced},
    ]


def _item_blueprint_bar(rows):
    options = _item_blueprint_options()
    counted = [(("in_stock",), _("Enough in stock")), (("below_min",), _("Not enough in stock")),
               (("out_of_stock",), _("None in stock")), (("no_min",), _("Min. stock not set")),
               (("no_supplier",), _("No supplier"))]
    return _keyed_bar(rows, _("Blueprints"), options, counted)


# One definition for the list's Stock boxes and the Overview's stock cards.
_BELOW_MIN_STOCK = Q(min_stock__isnull=False, stock__lt=F("min_stock"))


def _item_blueprint_rows(tracking):
    return _blueprint_columns_qs().filter(tracking=tracking).annotate(
        in_use=Exists(Item.objects.filter(blueprint=OuterRef("pk")))
        | Exists(BlueprintMaterial.objects.filter(item_blueprint=OuterRef("pk")))
        | Exists(InvoiceLine.objects.filter(blueprint=OuterRef("pk"), pending=True)),
    )


@login_required
def item_blueprint_list(request, lot):
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    table = "blueprint_lot" if lot else "blueprint_individual"
    _recall(request, table)
    q = (request.GET.get("q") or "").strip()
    qs = _item_blueprint_rows(tracking)
    if q:
        # Not a field list: the supplier side must be an Exists, or a row repeats per supplier.
        qs = qs.filter(_blueprint_search_q(q))

    # No schema columns: a blueprint's custom_fields is what its ITEMS carry, not values it holds.
    cols = _column_context(request, columns.item_blueprint(lot), table=table)
    filters = _row_filters(request)
    if filters["condition"] is not None:
        qs = qs.filter(filters["condition"])
    options = _item_blueprint_options()
    checked = set(_checked(request, "states", [o["key"] for o in options], _defaults(options), table))
    counted = qs
    narrow = _narrowing(options, checked)
    if narrow is not None:
        qs = qs.filter(narrow)
    qs = qs.annotate(stock_state=Case(
        *[When(o["q"], then=Value(o["key"])) for o in options if not o.get("plain")],
        output_field=TextField()))
    page_obj = _paginate(request, _sorted(request, qs, cols), table)
    section = "lot" if lot else "individual"
    ctx = {"page_obj": page_obj,
           "bar": _info_bar(request, _item_blueprint_bar(counted),
                            ItemBlueprint.objects.filter(tracking=tracking).count(),
                            page_obj.paginator.count, options),
           "q": q, "lot": lot,
           "status_options": options,
           "status_initial": {o["key"]: o["key"] in checked for o in options},
           **cols, **_filter_ctx(filters), **_ITEMS_NAV, **_section("items"),
           **_list_tabs(request, "items", f"{section}_blueprints"),
           **_import_button(request, f"{section}_blueprints")}
    return render(request, "inventory/_item_blueprint_table.html" if request.htmx else "inventory/item_blueprint_list.html", ctx)


@login_required
def item_blueprint_create(request):
    return _item_blueprint_form(request, None)


@login_required
def item_blueprint_edit(request, pk):
    return _item_blueprint_form(request, get_object_or_404(ItemBlueprint, pk=pk))


def _copy_sourcing(src, dst):
    for option in src.supplier_options.prefetch_related("price_tiers"):
        new = BlueprintSupplier.objects.create(
            blueprint=dst, supplier_id=option.supplier_id, lead_time_days=option.lead_time_days,
            supplier_code=option.supplier_code, position=option.position)
        for t in option.price_tiers.all():
            PriceTier.objects.create(blueprint_supplier=new, min_qty=t.min_qty,
                                     unit_price=t.unit_price)


# Decided once, at creation: changing it later would change what every item built from it means.
def _blueprint_tracking(instance, opened_with):
    if instance is not None:
        return instance.tracking
    return (opened_with if opened_with in ItemBlueprint.Tracking.values
            else ItemBlueprint.Tracking.INDIVIDUAL)


def _item_blueprint_form(request, instance):
    copy_from = ""
    if request.method == "POST":
        copy_from = request.POST.get("copy_from") or ""
        src = (ItemBlueprint.objects.filter(pk=copy_from).first()
               if instance is None and copy_from else None)
        tracking = _blueprint_tracking(instance, request.POST.get("tracking"))

        # A file input posts nothing, so initial carries a copy's picture.
        form = ItemBlueprintForm(request.POST, request.FILES, instance=instance, tracking=tracking,
                                 initial=_copy_image_initial(src))
        if form.is_valid():
            blueprint = form.save(commit=False)

            # The posted value is carried, never trusted: _blueprint_tracking is the only source.
            blueprint.tracking = tracking
            if src is not None:
                blueprint.custom_fields = src.custom_fields or []
            blueprint.save()
            if src is not None:
                _copy_sourcing(src, blueprint)
            if instance is None:
                log_activity(blueprint, Verb.CREATED, "created")
                ok(request, _("%(name)s created") % {"name": blueprint.name})
                return _hx_redirect(request, _next_url(request) or reverse(
                    "inventory:item_blueprint_preview", args=[blueprint.pk]))
            _report_edit(request, blueprint, form)
            return _hx_redirect(request, _next_url(request) or request.path)
        fail(request, _("Check the form"))
    else:
        # The schema and supplier rows have no controls here, so the source rides along in copy_from.
        src = None
        if instance is None and request.GET.get("copy"):
            src = ItemBlueprint.objects.filter(pk=request.GET.get("copy")).first()
        tracking = _blueprint_tracking(
            instance, src.tracking if src is not None else request.GET.get("tracking"))
        if src is not None:
            copy_from = str(src.pk)
            form = ItemBlueprintForm(tracking=tracking, initial={
                "name": _copy_name(ItemBlueprint, src.name),
                "image": src.image or None,
                "category": src.category_id,
                "manufacturer": src.manufacturer_id,
                "tracking": tracking,
                "unit": src.unit,
                "min_stock": src.min_stock,
                "note": src.note,
            })
        else:
            form = ItemBlueprintForm(instance=instance, tracking=tracking,
                                     initial={"tracking": tracking})
    lot = tracking == ItemBlueprint.Tracking.LOT
    return render(
        request,
        "inventory/item_blueprint_form.html",
        {
            "form": form,
            "instance": instance,
            "copy_from": copy_from,
            "lot": lot,
            **(_entity_page(instance, "edit") if instance else {}),
            "next": _next_url(request),
            **_ITEMS_NAV,
            **_section("items"),
        },
    )


# The FKs are PROTECT, but a soft delete never trips a constraint, so the rule is enforced here.
def _blueprint_in_use(blueprint):
    if isinstance(blueprint, ItemBlueprint):
        # A pending invoice line counts: Create pending items would make stock of a deleted blueprint.
        return (blueprint.items.exists() or blueprint.used_in_materials.exists()
                or blueprint.invoice_lines.filter(pending=True).exists())
    return blueprint.assemblies.exists()


def _reject_blueprint_delete(request, blueprint, list_route):
    if not _blueprint_in_use(blueprint):
        return None
    fail(request, _("In use"))
    return redirect(list_route)


@login_required
@require_POST
def item_blueprint_delete(request, pk):
    blueprint = get_object_or_404(ItemBlueprint, pk=pk)
    route = _blueprint_list_route(not blueprint.is_individual)
    refused = _reject_blueprint_delete(request, blueprint, route)
    if refused is not None:
        return refused
    name = blueprint.name  # read before the row goes
    log_activity(blueprint, Verb.DELETED, "deleted")
    blueprint.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return redirect(route)


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

# Faulty and still in service: a retired unit has been dealt with.
_FAULTY_IN_SERVICE = ("faulty", "not_retired")


def _item_deletable(item):
    if item.assembly_id:
        return False
    return not item.placements.all()  # any assembly commitment


# A lot's quantities are never summed: its blueprints mix units.
def _item_bar(rows, lot):
    options = _item_state_options(lot)
    if lot:
        return _keyed_bar(rows, _("Lots"), options, [(("empty",), _("Empty"))])
    counted = [(("warehouse",), _("Warehouse location")), (("location",), _("Other location")),
               (("user",), _("User")), (("overdue",), _("Overdue")), (("member",), _("In assembly")),
               (_FAULTY_IN_SERVICE, _("Faulty (not retired)")), (("reserved",), _("Reserved")),
               (("retired",), _("Retired"))]
    return _keyed_bar(rows, _("Items"), options, counted)


@login_required
def item_list(request, lot):
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    table = "item_lot" if lot else "item_individual"
    _recall(request, table)
    q = (request.GET.get("q") or "").strip()
    items = _with_assigned(
        Item.objects.filter(blueprint__tracking=tracking)
        .select_related(
            "blueprint", "blueprint__category", "blueprint__manufacturer", "customer",
            "assigned_location", "assigned_user", "assembly", "assembly__customer",
            "assembly__assigned_location", "assembly__assigned_user", "created_by", "updated_by",
        )
        .annotate(
            # Sorts by the EFFECTIVE customer the cell prints: an inherited value is never stored.
            sort_customer=Coalesce("customer__name", "assembly__customer__name",
                                   output_field=TextField()),
            sort_assigned=_sort_assigned(),
        )
    )
    # Read by _item_deletable on every row.
    items = items.prefetch_related("placements")
    if q:
        # No distinct: _item_search_q returns one row per item either way.
        items = items.filter(_item_search_q(q))

    item_options = _item_state_options(lot)
    section_bps = list(ItemBlueprint.objects.filter(tracking=tracking)
                       .values_list("name", "custom_fields"))
    section_schemas = [s for _n, s in section_bps]

    # Values from the whole section, not the narrowed list, so the filter's boxes do not come and go.
    cf_keys, checked, cf_groups, cf_ctx, cf_owners = _cf_field_context(
        request, table, section_bps, item_options,
        Item.objects.filter(blueprint__tracking=tracking)
        .values_list("field_values", flat=True))
    cf_cond = _cf_filter_condition(cf_groups, checked, "blueprint__custom_fields")
    if cf_cond is not None:
        items = items.filter(cf_cond)
    filters = _row_filters(request, dates=_assigned_dates())
    if filters["condition"] is not None:
        items = items.filter(filters["condition"])
    counted = items
    narrow = _narrowing(item_options, checked)
    if narrow is not None:
        items = items.filter(narrow)

    # The union over this section's blueprints, so a tick survives dropping a field and adding it back.
    cols = _column_context(request, columns.item(lot),
                           custom_fields.merge_column_options(section_schemas),
                           table=table, custom_keys=cf_keys, owners=cf_owners)
    items = _sorted(request, items, cols)
    page_obj = _paginate(request, items, table)

    rows = []
    for it in page_obj:
        own = {"assembly": it.assembly if it.assembly_id else None,
               "customer": it.effective_customer}
        own["in_assembly"] = _in_assembly(it)
        own["assigned"] = _assigned_hop(it)
        deletable = _item_deletable(it)
        block = "" if deletable else ("member" if it.assembly_id else "committed")
        if not lot:
            it.due_state = _due_state(it)
        quantity = (it.quantity or Decimal("0")) if lot else None
        rows.append({"item": it, "token": f"item:{it.id}", "quantity": quantity,
                     "amount_state": ("not_empty" if quantity else "empty") if lot else "",
                     "place_state": "" if lot else _place_state(own["assigned"]),
                     "maintenance_url": "" if lot else reverse("inventory:item_maintenance", args=[it.id]),
                     "deletable": deletable, "no_delete": block, **own})
    _attach_cf_cells(rows, cols["extra_columns"], lambda it: it.blueprint.custom_fields or [])

    # A lot's Assign modal offers warehouse locations only, the rule its edit form enforces.
    default_loc = SystemSettings.load().default_item_location
    if lot:
        locations = Location.objects.filter(warehouse=True)
        if default_loc is not None and not default_loc.warehouse:
            default_loc = None
    else:
        locations = Location.objects.all()
    ctx = {
        "rows": rows,
        "page_obj": page_obj,
        "bar": _info_bar(request, _item_bar(counted, lot),
                         Item.objects.filter(blueprint__tracking=tracking).count(), page_obj.paginator.count,
                         item_options),
        "q": q,
        "lot": lot,
        "locations": choices.ordered(locations),
        "users": choices.ordered(get_user_model().objects.filter(is_active=True)),
        "default_location_id": default_loc.pk if default_loc else "",
        "status_options": item_options,
        **cf_ctx,
        **cols,
        **_filter_ctx(filters),
        **_ITEMS_NAV,
        **_section("items"),
        **_list_tabs(request, "items", "lot" if lot else "individual"),
        **_import_button(request, "lot" if lot else "individual"),
    }
    return render(request, "inventory/_item_table.html" if request.htmx else "inventory/item_list.html", ctx)


@login_required
def item_create(request, lot):
    return _item_form(request, None, lot)


@login_required
def item_edit(request, pk):
    item = get_object_or_404(Item.objects.select_related("blueprint"), pk=pk)

    # The section is the item's own, never the URL's: the edit route is shared.
    return _item_form(request, item, not item.is_individual)


def _item_form(request, instance, lot):
    tracking = ItemBlueprint.Tracking.LOT if lot else ItemBlueprint.Tracking.INDIVIDUAL
    if request.method == "POST":
        # The copy source again, for its picture: the form posts to its own URL, ?copy= and all.
        copy_src = (Item.objects.filter(pk=request.GET.get("copy"), blueprint__tracking=tracking).first()
                    if instance is None and request.GET.get("copy") else None)
        form = ItemForm(request.POST, request.FILES, instance=instance, tracking=tracking,
                        initial=_copy_image_initial(copy_src))
        raw_values = request.POST.get("field_values_json") or "{}"
        if form.is_valid():
            item = form.save(commit=False)

            # Unique values are scoped to the SAME blueprint.
            exclude_pk = item.pk if instance else None

            def _taken(key, val, _bp=item.blueprint, _skip=exclude_pk):
                dup = Item.objects.filter(blueprint=_bp, **{f"field_values__{key}__iexact": val})
                return dup.exclude(pk=_skip).exists() if _skip else dup.exists()

            values, error = custom_fields.parse_values(
                item.blueprint.custom_fields or [], raw_values, dup_check=_taken
            )
            n = _batch_count(request) if instance is None else 1
            if not error and n > 1:
                error = custom_fields.batch_clash(item.blueprint.custom_fields, values)
            if not error:
                # Read before the assignment: save(commit=False) leaves the stored values on the instance.
                cf_changed = _custom_value_changes(
                    item.blueprint.custom_fields or [], item.field_values, values) if instance else []
                item.field_values = values

                # An emptied picker must beat Item.save's blueprint-picture inheritance, on rows 2..N too.
                adopt = not (instance is None and request.POST.get("image-clear"))
                item.save(adopt_blueprint_image=adopt)
                if instance is None:
                    _log_created(item)
                else:
                    _report_edit(request, item, form, extra=cf_changed)
                created = 1
                for _i in range(n - 1):
                    clone = Item(
                        blueprint=item.blueprint,

                        # The picture's NAME, or Item.save would give rows 2..N the blueprint's picture.
                        image=item.image.name or "",
                        quantity=item.quantity,
                        reserved=item.reserved,
                        faulty=item.faulty,
                        retired=item.retired,
                        customer=item.customer,
                        assigned_location=item.assigned_location,
                        assigned_user=item.assigned_user,
                        due_date=item.due_date,
                        assembly=item.assembly,
                        note=item.note,
                        field_values=dict(values),
                    )
                    clone.save(adopt_blueprint_image=adopt)
                    _log_created(clone)
                    created += 1
                if created > 1:
                    ok(request, ngettext("%(n)d item created", "%(n)d items created", created) % {"n": created})
                elif instance is None:
                    ok(request, _("%(name)s created") % {"name": item.display_name})
                    return _hx_redirect(request, _next_url(request) or reverse(
                        "inventory:item_preview", args=[item.pk]))
                return _hx_redirect(request, _next_url(request) or (
                    request.path if instance is not None else _item_list_route(lot)))
            fail(request, error)
        else:
            fail(request, _("Check the form"))
        field_values = _posted_field_values(request)
        selected = request.POST.get("blueprint") or (str(instance.blueprint_id) if instance else "")
    else:
        # The source must belong to THIS section, or its blueprint is not among the select's options.
        copy_pk = request.GET.get("copy")
        src = (Item.objects.filter(pk=copy_pk, blueprint__tracking=tracking).first()
               if copy_pk and not instance else None)
        if src is not None:
            q = src.quantity
            qty_init = None
            if q is not None:
                qty_init = q.quantize(Decimal(1)) if q == q.to_integral_value() else q.normalize()
            form = ItemForm(
                tracking=tracking,
                initial={
                    "blueprint": str(src.blueprint_id),
                    "name": "" if src.name_is_generated else _copy_name(Item, src.name),
                    "image": src.image or None,
                    "quantity": qty_init,
                    "reserved": src.reserved,
                    "faulty": src.faulty,
                    "retired": src.retired,
                    "customer": src.customer_id,
                    "note": src.note,
                }
            )
            selected = str(src.blueprint_id)
            field_values = dict(src.field_values or {})
        else:
            preselect = request.GET.get("blueprint") or ""
            form = ItemForm(instance=instance, tracking=tracking,
                            initial={"blueprint": preselect} if preselect and not instance else {})
            selected = str(instance.blueprint_id) if instance else preselect
            field_values = instance.field_values if instance else {}

    # Exactly the select's options: the Alpine renderer reads this by the select's value.
    blueprints_json = {
        str(bp.id): {
            "name": bp.name,
            "fields": bp.custom_fields or [],
            "decimal": bp.unit in DECIMAL_UNITS,
            "individual": bp.is_individual,
            "thumb": custom_images.thumb_url(bp.image),
            "image": custom_images.image_url(bp.image),
        }
        for bp in ItemBlueprint.objects.filter(tracking=tracking)
    }
    onhand = None
    if instance is not None and not instance.is_individual:
        onhand = instance.quantity or Decimal("0")
    return render(
        request,
        "inventory/item_form.html",
        {
            "form": form,
            "instance": instance,
            "locked_blueprint": instance.blueprint if instance else None,
            "blueprints_json": blueprints_json,
            "selected_blueprint_id": str(selected or ""),
            "field_values_data": field_values,
            "onhand": onhand,
            "warehouse_locations": choices.ordered(Location.objects.filter(warehouse=True)),
            **(_entity_page(instance, "edit") if instance else {}),
            **_section("items"),
            "next": _next_url(request),
            "lot": lot,
            **_ITEMS_NAV,
        },
    )


@login_required
@require_POST
def item_delete(request, pk):
    item = get_object_or_404(Item, pk=pk)
    route = _item_list_route(not item.is_individual)
    if not _item_deletable(item):
        fail(request, _("Part of an assembly"))
        return _hx_redirect(request, route)
    name = item.display_name  # read before the row goes
    log_activity(item, Verb.DELETED, "deleted")
    item.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, route)


@login_required
@require_POST
def item_adjust(request, pk):
    back = referer(request) or "inventory:lot_item_list"
    item = get_object_or_404(Item.objects.select_related("blueprint"), pk=pk)
    if item.is_individual:
        fail(request, _("Not a lot item"))
        return redirect(back)
    try:
        n = Decimal((request.POST.get("amount") or "").strip())
    except InvalidOperation:
        fail(request, _("Enter a number"))
        return redirect(back)
    if n <= 0:
        fail(request, _("Enter more than zero"))
        return redirect(back)
    if item.blueprint.unit not in DECIMAL_UNITS and n != n.to_integral_value():
        fail(request, _("Whole numbers only"))
        return redirect(back)

    action = request.POST.get("action")
    if action == "remove":
        if n > (item.quantity or Decimal("0")):
            fail(request, _("Only %(q)s on hand") % {"q": qty(item.quantity or Decimal("0"))})
            return redirect(back)
        item.quantity = (item.quantity or Decimal("0")) - n
        item.save()
        log_activity(item, Verb.EDITED, "on_hand_removed", n=plain_qty(n), unit=item.blueprint.unit)
        ok(request, _("%(n)s %(unit)s removed") % {"n": qty(n), "unit": item.blueprint.unit})
    elif action == "add":
        item.quantity = (item.quantity or Decimal("0")) + n
        item.save()
        log_activity(item, Verb.EDITED, "on_hand_added", n=plain_qty(n), unit=item.blueprint.unit)
        ok(request, _("%(n)s %(unit)s added") % {"n": qty(n), "unit": item.blueprint.unit})
    else:
        fail(request, _("Unknown action"))
    return redirect(back)


# ---------------------------------------------------------------------------
# Move and delete
# ---------------------------------------------------------------------------

def _back(request):
    return redirect(referer(request) or "inventory:individual_item_list")


# A user is named by email, so a toast cannot point at two colleagues who share a name.
def _target_label(location, user):
    if location:
        return location.name
    if user:
        return user.email
    return _("Unassigned")


def _resolve_target(request):
    ttype = request.POST.get("target_type") or "location"
    tid = request.POST.get("target_id") or ""
    if ttype == "user":
        user = (get_user_model().objects.filter(pk=tid, is_active=True).first()
                if tid.isdigit() else None)
        return (None, user, None if user else _("Choose a user"))
    loc = Location.objects.filter(pk=tid).first() if tid.isdigit() else None
    return (loc, None, None if loc else _("Choose a location"))


# Returns (due date, error). Only a user or a non-warehouse location holds one; the picker posts ISO.
def _posted_due(request, location, user):
    text = (request.POST.get("due_date") or "").strip()
    if not text or (user is None and (location is None or location.warehouse)):
        return None, None
    try:
        return datetime.date.fromisoformat(text), None
    except ValueError:
        return None, _("Invalid due date")


# A due date changed alone is an edit, not a move.
def _log_assign(obj, before):
    if _place(obj) == before:
        log_activity(obj, Verb.EDITED, "edited", **_bulk_params([gettext_noop("Due date")], []))
    else:
        _log_move(obj, before)


# The lot skips are defence in depth: this endpoint is shared by both lists.
@login_required
@require_POST
def item_move(request):
    tokens = request.POST.getlist("sel")
    if not tokens:
        fail(request, _("Nothing selected"))
        return _back(request)

    location, user, err = _resolve_target(request)
    due, due_err = _posted_due(request, location, user)
    if err or due_err:
        fail(request, err or due_err)
        return _back(request)

    dest_label = _target_label(location, user)
    dest_loc_id = location.pk if location else None
    dest_user_id = user.pk if user else None
    moved = 0
    skipped_same = 0
    skipped_member = 0
    skipped_user = 0
    skipped_nonwarehouse = 0
    last = ""
    for token in tokens:
        kind, _sep, sid = token.partition(":")
        if kind != "item" or not sid.isdigit():
            continue
        item = Item.objects.select_related("blueprint").filter(pk=int(sid)).first()
        if not item:
            continue
        if item.assembly_id:
            skipped_member += 1
            continue
        if not item.is_individual:
            if user is not None:
                skipped_user += 1
                continue
            if not location.warehouse:
                skipped_nonwarehouse += 1
                continue
        if (item.assigned_location_id == dest_loc_id and item.assigned_user_id == dest_user_id
                and item.due_date == due):
            skipped_same += 1
            continue
        before = _place(item)
        item.assigned_location = location
        item.assigned_user = user
        item.due_date = due
        item.save()
        _log_assign(item, before)
        moved += 1
        last = item.display_name

    skipped = skipped_member + skipped_user + skipped_nonwarehouse
    if not moved:
        if skipped_user:
            fail(request, _("A lot cannot go to a user"))
        elif skipped_nonwarehouse:
            fail(request, _("A lot needs a warehouse location"))
        elif skipped_member:
            fail(request, _("Part of an assembly"))
        elif skipped_same:
            fail(request, _("Already there"))
        else:
            fail(request, _("Nothing assigned"))
        return _back(request)
    if skipped:
        fail(request, ngettext("%(n)d row skipped", "%(n)d rows skipped", skipped) % {"n": skipped})
    if moved == 1:
        ok(request, _("%(name)s assigned to %(dest)s") % {"name": last, "dest": dest_label})
    else:
        ok(request, ngettext("%(n)d item assigned to %(dest)s", "%(n)d items assigned to %(dest)s", moved)
           % {"n": moved, "dest": dest_label})
    return _back(request)


@login_required
@require_POST
def item_bulk_delete(request):
    ids = {
        int(sid)
        for kind, _sep, sid in (t.partition(":") for t in request.POST.getlist("sel"))
        if kind == "item" and sid.isdigit()
    }
    deleted = 0
    qs = list(Item.objects.filter(pk__in=ids).select_related("assigned_location")
              .prefetch_related("placements"))
    rows = [i for i in qs if _item_deletable(i)]
    skipped = len(qs) - len(rows)

    # Which control, not how many rows: tableTools posts "how", and len(rows) would misreport both ways.
    batch = _delete_batch() if request.POST.get("how") == "bulk" else None
    for item in rows:
        log_activity(item, Verb.DELETED, "deleted")
        item.delete(batch=batch)
        deleted += 1
    if not deleted:
        fail(request, _("Part of an assembly") if skipped else _("Nothing selected"))
        return _back(request)
    if deleted == 1:
        ok(request, _("%(name)s deleted") % {"name": rows[0].display_name})
    else:
        ok(request, ngettext("%(n)d item deleted", "%(n)d items deleted", deleted) % {"n": deleted})
    if skipped:
        fail(request, ngettext("%(n)d item skipped", "%(n)d items skipped", skipped) % {"n": skipped})
    return _back(request)


# ---------------------------------------------------------------------------
# Mass edit
# ---------------------------------------------------------------------------

def _bulk_ids(tokens, kind):
    return {
        int(sid)
        for k, _sep, sid in (t.partition(":") for t in tokens)
        if k == kind and sid.isdigit()
    }


def _bulk_flag_fields():
    return [("faulty", gettext_lazy("Faulty")), ("reserved", gettext_lazy("Reserved")),
            ("retired", gettext_lazy("Retired"))]



def _bulk_cf(objects):
    if len({o.blueprint_id for o in objects}) == 1:
        return (objects[0].blueprint.custom_fields or []), False
    return [], any(o.blueprint.custom_fields for o in objects)


def _bulk_refuse(request, why=None):
    fail(request, why or _("Nothing saved"))


def _bulk_picked(request, names, cf_fields):
    picked ={n for n in names if request.POST.get("apply_" + n)}
    picked |= {
        "cf:" + f["key"] for f in cf_fields
        if f.get("key") and request.POST.get("apply_cf_" + f["key"])
    }
    return picked


# Returns (location, user, error): error is None on success, a sentence, or "" for the generic one.
def _bulk_target(request, lot):
    if (request.POST.get("assign_mode") or "location") == "user":
        if lot:
            return None, None, ""
        uid = request.POST.get("assigned_user") or ""
        user = (get_user_model().objects.filter(pk=uid, is_active=True).first()
                if uid.isdigit() else None)
        return (None, user, None) if user else (None, None, _("Choose a user"))
    lid = request.POST.get("assigned_location") or ""
    if not lid:
        return None, None, _("Choose a location")
    loc = Location.objects.filter(pk=lid).first() if lid.isdigit() else None
    if loc is None or (lot and not loc.warehouse):
        return None, None, ""
    return loc, None, None


# Every label passed in must be the English source (gettext_noop, source): it is translated when shown.
def _bulk_params(fields, flags, state=None):
    seen = set()
    return {"fields": [f for f in fields if not (f in seen or seen.add(f))], "flags": flags,
            "state": state or ""}


def _bulk_cf_apply(obj, cf_fields, picked):
    moved = []
    values = dict(obj.field_values or {})
    for f in cf_fields:
        key = f.get("key")
        if not key or ("cf:" + key) not in picked:
            continue
        if _field_value_differs(values.get(key), f["_bulk_value"]):
            values[key] = f["_bulk_value"]
            label = f.get("label") or key
            moved.append(label[0].upper() + label[1:])
        else:
            values[key] = f["_bulk_value"]
    obj.field_values = values
    return moved


# A unique value fits one row only, so it is taken only when exactly one row is ticked.
def _bulk_cf_values(request, cf_fields, picked, rows):
    one = rows[0] if len(rows) == 1 else None
    for f in cf_fields:
        key = f.get("key")
        if not key or ("cf:" + key) not in picked:
            continue
        if f.get("unique") and one is None:
            return _("%(field)s must be unique") % {"field": f.get("label") or key}
        raw = request.POST.get("cf_" + key)
        f["_bulk_value"] = custom_fields.coerce(f, raw)
        if f.get("type") == "date" and not f["_bulk_value"] and (raw or "").strip():
            return _("Invalid date in %(field)s") % {"field": f.get("label") or key}
        if f.get("unique") and f["_bulk_value"] and _cf_taken(one, key, f["_bulk_value"]):
            return _("%(fields)s already used") % {"fields": f.get("label") or key}
    return None


# Among the row's blueprint's rows when it has a blueprint, else the whole list, as its edit form checks.
def _cf_taken(obj, key, value):
    rows = type(obj).objects.filter(**{"field_values__%s__iexact" % key: value}).exclude(pk=obj.pk)
    if hasattr(obj, "blueprint_id"):
        rows = rows.filter(blueprint_id=obj.blueprint_id)
    return rows.exists()


# A one-row mass edit may rename its row, under the edit form's rules. Returns (name, refusal).
def _bulk_name(request, obj):
    field = type(obj)._meta.get_field(obj.NAME_FIELD)
    try:
        name = forms.CharField(max_length=field.max_length, required=False,
                               validators=[csv_import.not_email]).clean(request.POST.get("name"))
    except forms.ValidationError as e:
        return None, e.messages[0]
    return name, (name_refusal(type(obj), name, obj) if name else None)


# Blank asks for the generated name, so a row already named that way does not change.
def _bulk_name_moves(obj, name):
    return obj.name != (name or getattr(obj, "generated_name", ""))


# Thumbnail shows the picture every ticked row has, the images icon when they differ, else none.
def _bulk_images(rows):
    names = {r.image.name or "" for r in rows}
    return {"common_image": rows[0].image if len(names) == 1 and rows[0].image else None,
            "mixed_images": len(names) > 1}


# Returns (name, refusal): "" removes, None keeps each row's. A new one is stored once and shared by name.
def _bulk_image(request, rows):
    form = BulkThumbnailForm(request.POST, request.FILES)
    if not form.is_valid():
        return None, form.errors["image"][0]
    image = form.cleaned_data["image"]
    if image:
        return custom_images.store_upload(rows[0], image), None
    return ("" if image is False else None), None


def _bulk_report(request, changed):
    ok(request, ngettext("%(n)d row saved", "%(n)d rows saved", changed) % {"n": changed} if changed
       else _("Nothing changed"))


@login_required
def item_bulk_edit_form(request):
    items = list(Item.objects.select_related("blueprint", "assembly")
                 .filter(pk__in=_bulk_ids(request.GET.getlist("sel"), "item")).order_by("-id"))
    if not items:
        return HttpResponse("")

    # Each list shows one kind, so items[0] speaks for all; the POST refuses a mix.
    lot = not items[0].is_individual
    cf_fields, cf_mixed = _bulk_cf(items)
    default_loc = SystemSettings.load().default_item_location
    if lot and default_loc is not None and not default_loc.warehouse:
        default_loc = None
    return render(request, "inventory/_bulk_edit_modal.html", {
        "action": reverse("inventory:item_bulk_edit"),
        "tokens": [f"item:{i.pk}" for i in items],
        "sub": (ngettext("This edit affects %(n)d lot.", "This edit affects %(n)d lots.", len(items)) if lot
                else ngettext("This edit affects %(n)d item.", "This edit affects %(n)d items.", len(items)))
        % {"n": len(items)},
        "single": len(items) == 1,
        **_bulk_images(items),
        "lot": lot,
        "bool_fields": [] if lot else _bulk_flag_fields(),
        "member_lock": any(i.assembly_id for i in items),
        "locations": choices.ordered(Location.objects.filter(warehouse=True) if lot else Location.objects.all()),
        "users": choices.ordered(get_user_model().objects.filter(is_active=True)),
        "customers": choices.ordered(Customer.objects.all()),
        "default_location_id": default_loc.pk if default_loc else "",
        "cf_fields": cf_fields,
        "cf_mixed": cf_mixed,
    })


@login_required
@require_POST
def item_bulk_edit(request):
    items = list(Item.objects.select_related("blueprint", "assembly")
                 .filter(pk__in=_bulk_ids(request.POST.getlist("sel"), "item")))
    if not items:
        fail(request, _("Nothing selected"))
        return _back(request)
    if len({i.is_individual for i in items}) > 1:
        _bulk_refuse(request)
        return _back(request)
    lot = not items[0].is_individual
    cf_fields, _mixed = _bulk_cf(items)
    bool_fields = [] if lot else _bulk_flag_fields()
    names = (["image", "placement", "note"] + ([] if lot else ["customer"]) + [n for n, _l in bool_fields]
             + (["name"] if len(items) == 1 else []))
    picked = _bulk_picked(request, names, cf_fields)
    if not picked:
        fail(request, _("No field ticked"))
        return _back(request)

    # The dialog only hides these rows; this is the real guard.
    if {"placement", "customer"} & picked and any(i.assembly_id for i in items):
        _bulk_refuse(request)
        return _back(request)

    name = None
    if "name" in picked:
        name, why = _bulk_name(request, items[0])
        if why:
            _bulk_refuse(request, why)
            return _back(request)
    location = user = customer = due = None
    if "placement" in picked:
        location, user, err = _bulk_target(request, lot)
        if err is None:
            due, err = _posted_due(request, location, user)
        if err is not None:
            _bulk_refuse(request, err or None)  # "" means "use the generic sentence"
            return _back(request)
    if "customer" in picked:
        cid = request.POST.get("customer") or ""
        if cid:
            customer = Customer.objects.filter(pk=cid).first() if cid.isdigit() else None
            if customer is None:
                _bulk_refuse(request)
                return _back(request)
    cf_error = _bulk_cf_values(request, cf_fields, picked, items)
    if cf_error:
        _bulk_refuse(request, cf_error)
        return _back(request)
    note = request.POST.get("note") or ""
    image = None
    if "image" in picked:
        image, why = _bulk_image(request, items)
        if why:
            _bulk_refuse(request, why)
            return _back(request)

    changed = 0
    for item in items:
        moved, flags, before = [], [], None
        if "name" in picked and _bulk_name_moves(item, name):
            item.name = name
            moved.append(gettext_noop("Name"))
        if image is not None and (item.image.name or "") != image:
            item.image = image or None
            moved.append(gettext_noop("Thumbnail"))
        # As in the Assign dialog: the date given is the new loan's, so an empty one clears the old.
        if "placement" in picked and (
                item.assigned_location_id != (location.pk if location else None)
                or item.assigned_user_id != (user.pk if user else None) or item.due_date != due):
            before = _place(item)
            item.assigned_location, item.assigned_user, item.due_date = location, user, due
        if "customer" in picked and item.customer_id != (customer.pk if customer else None):
            item.customer = customer
            moved.append(gettext_noop("Customer"))
        if "note" in picked and _field_value_differs(item.note, note):
            item.note = note
            moved.append(gettext_noop("Note"))
        for name, label in bool_fields:
            if name in picked:
                new = bool(request.POST.get(name))
                if getattr(item, name) != new:
                    setattr(item, name, new)
                    flags.append([source(str, label), new])
        moved += _bulk_cf_apply(item, cf_fields, picked)
        if not moved and not flags and before is None:
            continue
        item.save()
        if moved or flags:
            log_activity(item, Verb.EDITED, "edited", **_bulk_params(moved, flags))
        if before is not None:
            _log_assign(item, before)
        changed += 1
    _bulk_report(request, changed)
    return _back(request)


@login_required
def assembly_bulk_edit_form(request):
    assemblies = list(Assembly.objects.select_related("blueprint")
                      .filter(pk__in=_bulk_ids(request.GET.getlist("sel"), "assembly"))
                      .order_by("-id"))
    if not assemblies:
        return HttpResponse("")
    cf_fields, cf_mixed = _bulk_cf(assemblies)
    default_loc = SystemSettings.load().default_item_location
    return render(request, "inventory/_bulk_edit_modal.html", {
        "action": reverse("inventory:assembly_bulk_edit"),
        "tokens": [f"assembly:{a.pk}" for a in assemblies],
        "sub": ngettext("This edit affects %(n)d assembly.", "This edit affects %(n)d assemblies.",
                        len(assemblies)) % {"n": len(assemblies)},
        "single": len(assemblies) == 1,
        **_bulk_images(assemblies),
        "lot": False,
        "statuses": Assembly.Status.choices,
        "member_lock": False,
        "locations": choices.ordered(Location.objects.all()),
        "users": choices.ordered(get_user_model().objects.filter(is_active=True)),
        "customers": choices.ordered(Customer.objects.all()),
        "manufacturers": choices.ordered(Partner.objects.filter(role__in=Partner.MANUFACTURERS)),
        "default_location_id": default_loc.pk if default_loc else "",
        "cf_fields": cf_fields,
        "cf_mixed": cf_mixed,
    })


@login_required
@require_POST
def assembly_bulk_edit(request):
    assemblies = list(Assembly.objects.select_related("blueprint")
                      .filter(pk__in=_bulk_ids(request.POST.getlist("sel"), "assembly")))
    if not assemblies:
        fail(request, _("Nothing selected"))
        return _back(request)
    cf_fields, _mixed = _bulk_cf(assemblies)
    picked = _bulk_picked(
        request, ["image", "status", "placement", "customer", "manufacturer", "note"]
        + (["name"] if len(assemblies) == 1 else []), cf_fields)
    if not picked:
        fail(request, _("No field ticked"))
        return _back(request)

    name = None
    if "name" in picked:
        name, why = _bulk_name(request, assemblies[0])
        if why:
            _bulk_refuse(request, why)
            return _back(request)
    location = user = customer = manufacturer = due = None
    if "placement" in picked:
        location, user, err = _bulk_target(request, False)
        if err is None:
            due, err = _posted_due(request, location, user)
        if err is not None:
            _bulk_refuse(request, err or None)  # "" means "use the generic sentence"
            return _back(request)
    if "customer" in picked:
        cid = request.POST.get("customer") or ""
        if cid:
            customer = Customer.objects.filter(pk=cid).first() if cid.isdigit() else None
            if customer is None:
                _bulk_refuse(request)
                return _back(request)
    if "manufacturer" in picked:
        mid = request.POST.get("manufacturer") or ""
        if mid:
            manufacturer = (Partner.objects.filter(pk=mid, role__in=Partner.MANUFACTURERS).first()
                            if mid.isdigit() else None)
            if manufacturer is None:
                _bulk_refuse(request)
                return _back(request)
    cf_error = _bulk_cf_values(request, cf_fields, picked, assemblies)
    if cf_error:
        _bulk_refuse(request, cf_error)
        return _back(request)
    note = request.POST.get("note") or ""
    status = request.POST.get("status") or ""
    if "status" in picked:
        if status not in Assembly.Status.values:
            _bulk_refuse(request, _("Choose a status."))
            return _back(request)

        # The form's rule: a status already held stays, a new completed one needs every material in.
        builds = _assembly_states(assemblies)
        if status == Assembly.Status.COMPLETED and any(a.status != status and not builds[a.pk].met
                                                        for a in assemblies):
            _bulk_refuse(request, _("Some of the ticked assemblies are still missing items, so they "
                                    "cannot be completed."))
            return _back(request)
    image = None
    if "image" in picked:
        image, why = _bulk_image(request, assemblies)
        if why:
            _bulk_refuse(request, why)
            return _back(request)

    changed = 0
    for a in assemblies:
        moved, before = [], None
        if "name" in picked and _bulk_name_moves(a, name):
            a.name = name
            moved.append(gettext_noop("Name"))
        if image is not None and (a.image.name or "") != image:
            a.image = image or None
            moved.append(gettext_noop("Thumbnail"))
        if "placement" in picked and (
                a.assigned_location_id != (location.pk if location else None)
                or a.assigned_user_id != (user.pk if user else None) or a.due_date != due):
            before = _place(a)
            a.assigned_location, a.assigned_user, a.due_date = location, user, due
        if "customer" in picked and a.customer_id != (customer.pk if customer else None):
            a.customer = customer
            moved.append(gettext_noop("Customer"))
        if "manufacturer" in picked and a.manufacturer_id != (manufacturer.pk if manufacturer else None):
            a.manufacturer = manufacturer
            moved.append(gettext_noop("Manufacturer"))
        if "note" in picked and _field_value_differs(a.note, note):
            a.note = note
            moved.append(gettext_noop("Note"))
        status_moved = "status" in picked and a.status != status
        if status_moved:
            a.status = status
        moved += _bulk_cf_apply(a, cf_fields, picked)
        if not moved and not status_moved and before is None:
            continue
        a.save()

        # The same sentence assembly_edit logs: the status reached.
        state = source(str, a.get_status_display()) if status_moved else None
        if moved or status_moved:
            log_activity(a, Verb.EDITED, "edited", **_bulk_params(moved, [], state))
        if before is not None:
            _log_assign(a, before)
        changed += 1
    _bulk_report(request, changed)
    return _back(request)


# ---------------------------------------------------------------------------
# Assembly move and delete
# ---------------------------------------------------------------------------

@login_required
@require_POST
def assembly_move(request):
    tokens = request.POST.getlist("sel")
    if not tokens:
        fail(request, _("Nothing selected"))
        return _back(request)

    location, user, err = _resolve_target(request)
    due, due_err = _posted_due(request, location, user)
    if err or due_err:
        fail(request, err or due_err)
        return _back(request)

    dest_label = _target_label(location, user)
    dest_loc_id = location.pk if location else None
    dest_user_id = user.pk if user else None
    moved = 0
    skipped_same = 0
    last = ""
    for token in tokens:
        kind, _sep, sid = token.partition(":")
        if kind != "assembly" or not sid.isdigit():
            continue
        assembly = Assembly.objects.filter(pk=int(sid)).first()
        if not assembly:
            continue
        if (assembly.assigned_location_id == dest_loc_id
                and assembly.assigned_user_id == dest_user_id and assembly.due_date == due):
            skipped_same += 1
            continue
        before = _place(assembly)
        assembly.assigned_location = location
        assembly.assigned_user = user
        assembly.due_date = due
        assembly.save()
        _log_assign(assembly, before)
        moved += 1
        last = assembly.display_name

    if not moved:
        fail(request, _("Already there") if skipped_same else _("Nothing assigned"))
    elif moved == 1:
        ok(request, _("%(name)s assigned to %(dest)s") % {"name": last, "dest": dest_label})
    else:
        ok(request, ngettext("%(n)d assembly assigned to %(dest)s", "%(n)d assemblies assigned to %(dest)s",
                             moved) % {"n": moved, "dest": dest_label})
    return _back(request)


def _selected_assembly_ids(tokens):
    return {
        int(sid)
        for kind, _sep, sid in (t.partition(":") for t in tokens)
        if kind == "assembly" and sid.isdigit()
    }


@login_required
def assembly_bulk_delete_confirm(request):
    tokens = request.GET.getlist("sel")
    ids = _selected_assembly_ids(tokens)
    assemblies = list(Assembly.objects.filter(pk__in=ids))
    return render(request, "inventory/_assembly_bulk_delete_modal.html", {
        "trees": [_assembly_contents(a) for a in assemblies],
        "tokens": ["assembly:%s" % a.pk for a in assemblies],
        "count": len(assemblies),
        **_tree_delete_off(request.user),
    })


@login_required
@require_POST
def assembly_bulk_delete(request):
    ids = _selected_assembly_ids(request.POST.getlist("sel"))
    with_contents = request.POST.get("mode") == "tree"
    if with_contents and _tree_delete_off(request.user)["tree_off"]:
        return perms.refuse(request, perms.Level.DELETE)
    deleted = 0
    rows = list(Assembly.objects.select_related("assigned_location").filter(pk__in=ids))

    # One batch per click, member items included, even for a single row.
    batch = _delete_batch()
    for assembly in rows:
        _delete_assembly(assembly, with_contents, batch=batch)
        deleted += 1
    if deleted == 1:
        ok(request, _("%(name)s deleted") % {"name": rows[0].display_name})
    elif deleted:
        ok(request, ngettext("%(n)d assembly deleted", "%(n)d assemblies deleted", deleted) % {"n": deleted})
    else:
        fail(request, _("Nothing selected"))
    return _back(request)


# ---------------------------------------------------------------------------
# QR labels
# ---------------------------------------------------------------------------

LABELABLE = {
    "item": (Item, "inventory:item_preview"),
    "assembly": (Assembly, "inventory:assembly_preview"),
}


def _label_rows(tokens):
    piles = {}
    pile_ids = [int(sid) for kind, _sep, sid in (t.partition(":") for t in tokens)
                if kind == "placement" and sid.isdigit()]
    if pile_ids:
        piles = dict(ItemPlacement.objects.filter(pk__in=pile_ids).values_list("pk", "item_id"))
    wanted, seen = [], set()
    for token in tokens:
        kind, _sep, sid = token.partition(":")
        if not sid.isdigit():
            continue
        pk = int(sid)
        if kind == "placement":
            kind, pk = "item", piles.get(pk)
        if kind not in LABELABLE or pk is None or (kind, pk) in seen:
            continue
        seen.add((kind, pk))
        wanted.append((kind, pk))
    found = {}
    for kind in LABELABLE:
        pks = [pk for k, pk in wanted if k == kind]
        if pks:
            found.update({(kind, o.pk): o
                          for o in LABELABLE[kind][0].objects.filter(pk__in=pks)})
    return [(k, found[(k, pk)]) for k, pk in wanted if (k, pk) in found]


def _label_url(kind, obj):
    return settings.PUBLIC_URL.rstrip("/") + reverse(LABELABLE[kind][1], args=[obj.pk])


def _label_job(kind, obj):
    return ("#%d" % obj.pk, _label_url(kind, obj))


def _label_sample():
    return (_("#<ID>"),
            settings.PUBLIC_URL.rstrip("/") + reverse("inventory:item_preview", args=[1]))


def _label_size(plan):
    width, height = (round(v / labels.MM, 1) for v in plan["page"])
    return _("%(w)g x %(h)g mm") % {"w": width, "h": height}


# Filtered by key, not merged whole, so an old stored design cannot leak its sheet into print options.
def _label_spec(user):
    stored = SystemSettings.load().label_spec or {}
    data = {k: v for k, v in stored.items() if k in labels.DESIGN_KEYS}
    data.update({k: v for k, v in (user.label_prefs or {}).items() if k in labels.PRINT_KEYS})
    return labels.spec_from(data)


def _remember_print_prefs(user, spec):
    prefs = {k: spec[k] for k in labels.PRINT_KEYS}
    if user.label_prefs != prefs:
        user.label_prefs = prefs
        user.save(update_fields=["label_prefs", "updated_at"])
    return prefs


def _label_design_context(spec):
    sample_id, sample_url = _label_sample()
    plan = labels.layout(spec, sample_id, spec["show"] != "text")
    return {
        "spec": spec,
        "preview_svg": mark_safe(labels.svg(spec, sample_id, sample_url)),
        "label_facts": _label_size(plan),
    }


def _label_print_context(spec, count):
    sample_id, sample_url = _label_sample()
    plan = labels.layout(spec, sample_id, spec["show"] != "text")
    size = _label_size(plan)
    total = ngettext("%(n)d label", "%(n)d labels", count) % {"n": count}
    sheet = labels.sheet_svg(spec, sample_id, sample_url, count) if spec["sheet"] else None
    if not spec["sheet"]:
        facts = "%s, %s, %s, %s" % (size, _("one per page"), total,
                                    ngettext("%(n)d page", "%(n)d pages", count) % {"n": count})
    elif sheet is None:
        facts = "%s, %s" % (size, _("too big for this paper"))
    else:
        cols, rows, _page = labels.sheet_grid(spec, plan["page"])
        per_page = cols * rows
        sheets = -(-count // per_page)
        facts = "%s, %s, %s, %s" % (size,
                                    _("%(n)d per sheet (%(cols)d x %(rows)d)")
                                    % {"n": per_page, "cols": cols, "rows": rows},
                                    total, ngettext("%(n)d sheet", "%(n)d sheets", sheets) % {"n": sheets})
    return {
        "spec": spec,
        "preview_svg": mark_safe(sheet or labels.svg(spec, sample_id, sample_url)),
        "label_facts": facts,
    }


@login_required
@perms.require(admin=True)
def label_design(request):
    if request.method == "POST":
        # Design keys only: the print options are per user, never the install's.
        design = {k: v for k, v in labels.spec_from(request.POST).items()
                  if k in labels.DESIGN_KEYS}
        current = SystemSettings.load()

        # Not update_fields: SystemSettings.save also maintains backup_auto_since.
        if current.label_spec != design:
            current.label_spec = design
            current.save()
            ok(request, _("Label design saved"))
        else:
            ok(request, _("Nothing changed"))
        return redirect("label_design")

    context = {
        "choices": labels.choices(),
        "section": _("Label design"), "section_icon": "icons/lucide/qr.html",
    }
    context.update(_label_design_context(_label_spec(request.user)))
    return render(request, "inventory/label_design.html", context)


@login_required
@perms.require(admin=True)
def label_preview(request):
    return render(request, "inventory/_label_preview.html",
                  _label_design_context(labels.spec_from(request.GET)))


def _label_modal_context(request, tokens):
    spec = _label_spec(request.user)
    n, kinds = len(tokens), {t.partition(":")[0] for t in tokens}
    if kinds == {"assembly"}:
        sub = ngettext("Generating labels for %(n)d assembly.", "Generating labels for %(n)d assemblies.", n)
    elif kinds == {"item"}:
        sub = ngettext("Generating labels for %(n)d item.", "Generating labels for %(n)d items.", n)
    else:
        sub = ngettext("Generating labels for %(n)d record.", "Generating labels for %(n)d records.", n)
    context = {"choices": labels.choices(), "tokens": tokens, "copies_max": labels.COPIES_MAX,
               "sub": sub % {"n": n}}
    context.update(_label_print_context(spec, len(tokens) * spec["copies"]))
    return context


def _label_modal(request, tokens):
    if not tokens:
        fail(request, _("Nothing selected"))
        return render(request, "_toasts_oob.html")
    return render(request, "inventory/_label_print_modal.html", _label_modal_context(request, tokens))


def _item_tokens(items):
    return ["item:%d" % pk for pk in items.values_list("pk", flat=True)]


@login_required
def label_print_form(request):
    rows = _label_rows(request.GET.getlist("sel"))
    return _label_modal(request, ["%s:%d" % (kind, obj.pk) for kind, obj in rows])


@login_required
def label_print_preview(request):
    data = dict(_label_spec(request.user))
    data.update({k: request.GET.get(k) for k in labels.PRINT_KEYS if k in request.GET})
    try:
        count = max(1, int(request.GET.get("n", 1)))
    except (TypeError, ValueError):
        count = 1
    spec = labels.spec_from(data)
    _remember_print_prefs(request.user, spec)
    return render(request, "inventory/_label_print_preview.html",
                  _label_print_context(spec, count * spec["copies"]))


# The look comes from the stored design, never this request: only PRINT_KEYS come off the form.
@login_required
@require_POST
def label_pdf(request):
    rows = _label_rows(request.POST.getlist("sel"))
    if not rows:
        fail(request, _("Nothing selected"))
        return redirect(referer(request) or "inventory:individual_item_list")
    prefs = _remember_print_prefs(request.user, labels.spec_from(request.POST))
    stored = SystemSettings.load().label_spec or {}
    data = {k: v for k, v in stored.items() if k in labels.DESIGN_KEYS}
    data.update(prefs)
    spec = labels.spec_from(data)
    jobs = [job for kind, obj in rows for job in [_label_job(kind, obj)] * spec["copies"]]
    resp = HttpResponse(labels.pdf(spec, jobs), content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="jaitool-labels.pdf"'
    return resp


# ---------------------------------------------------------------------------
# Assembly blueprints
# ---------------------------------------------------------------------------

def _assembly_blueprint_form(request, instance):
    copy_from = ""
    if request.method == "POST":
        creating = instance is None
        copy_from = request.POST.get("copy_from") or ""
        src = (AssemblyBlueprint.objects.filter(pk=copy_from).first()
               if creating and copy_from else None)

        # A file input posts nothing, so a copy's picture has to come in through initial.
        form = AssemblyBlueprintForm(request.POST, request.FILES, instance=instance,
                                     initial=_copy_image_initial(src))
        if form.is_valid():
            blueprint = form.save(commit=False)
            if src is not None:
                blueprint.custom_fields = src.custom_fields or []
            blueprint.save()
            if creating:
                if src is not None:
                    for m in src.materials.all():
                        BlueprintMaterial.objects.create(
                            assembly_blueprint=blueprint, item_blueprint_id=m.item_blueprint_id,
                            qty=m.qty, position=m.position)
                log_activity(blueprint, Verb.CREATED, "created")
                ok(request, _("%(name)s created") % {"name": blueprint.name})
                return _hx_redirect(request, "inventory:assembly_blueprint_preview", pk=blueprint.pk)
            _report_edit(request, blueprint, form)
            return _hx_redirect(request, _next_url(request) or request.path)
        fail(request, _("Check the form"))
    else:
        src = None
        if instance is None and request.GET.get("copy"):
            src = AssemblyBlueprint.objects.filter(pk=request.GET.get("copy")).first()
        if src is not None:
            copy_from = str(src.pk)
            form = AssemblyBlueprintForm(initial={
                "name": _copy_name(AssemblyBlueprint, src.name),
                "image": src.image or None,
                "min_buildable": src.min_buildable,
                "note": src.note})
        else:
            form = AssemblyBlueprintForm(instance=instance)
    return render(request, "inventory/assembly_blueprint_form.html", {
        "form": form,
        "instance": instance,
        "copy_from": copy_from,
        **(_entity_page(instance, "edit") if instance else {}),
        "next": _next_url(request),
        **_section("assembly"),
    })


def _blueprint_added_ctx(request, blueprint):
    _recall(request, "blueprint_materials", dates=False)
    q = (request.GET.get("q") or "").strip()
    lines = {m.item_blueprint_id: m for m in blueprint.materials.all()}
    qs = ItemBlueprint.objects.select_related("category").filter(pk__in=lines).annotate(
        amount=Subquery(blueprint.materials.filter(item_blueprint=OuterRef("pk")).values("qty")[:1]))
    if q:
        qs = qs.filter(_blueprint_search_q(q))
    cols = _plain_columns(columns.blueprint_material(amount=True))
    qs = _sorted(request, qs, cols, base=request.path, target="#items-region", extra="frag=items",
                 include="[name=q]")
    page = _paginate(request, qs, "blueprint_materials")
    for t in page:
        t.line = lines[t.pk]
    return {"blueprint": blueprint, "page_obj": page, "q": q, **cols}


# Every key and param is prefixed with "a": both tables share one page, one context and one query string.
def _blueprint_available_ctx(request, blueprint):
    aq = (request.GET.get("aq") or "").strip()
    qs = ItemBlueprint.objects.select_related("category").exclude(
        pk__in=blueprint.materials.values_list("item_blueprint_id", flat=True))
    if aq:
        qs = qs.filter(_blueprint_search_q(aq))
    cols = _plain_columns(columns.blueprint_material())
    qs = _sorted(request, qs, cols, param="asort", base=request.path, target="#available-region",
                 extra="frag=available", include="[name=aq]")
    ctx = {"a" + k: v for k, v in cols.items()}
    ctx.update({"blueprint": blueprint, "aq": aq,
                "avail_page":_paginate(request, qs, "blueprint_available", param="apage",
                                        size_param="asize")})
    return ctx


@login_required
def assembly_blueprint_items(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    frag = request.GET.get("frag")
    if request.htmx and frag == "items":
        return render(request, "inventory/_blueprint_materials_table.html",
                      _blueprint_added_ctx(request, blueprint))
    if request.htmx and frag == "available":
        return render(request, "inventory/_blueprint_available_table.html",
                      _blueprint_available_ctx(request, blueprint))
    ctx = {**_entity_page(blueprint, "items"),
           **_blueprint_added_ctx(request, blueprint),
           **_blueprint_available_ctx(request, blueprint)}
    return render(request, "inventory/assembly_blueprint_items.html", ctx)


@login_required
@require_POST
def assembly_blueprint_add_material(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    picked = [int(v) for v in _picked(request) if v.isdigit()]
    if not picked:
        fail(request, _("Nothing selected"))
        return redirect("inventory:assembly_blueprint_items", pk=pk)
    found = ItemBlueprint.objects.in_bulk(picked)
    taken = set(blueprint.materials.values_list("item_blueprint_id", flat=True))
    pos = blueprint.materials.aggregate(m=Max("position"))["m"] or 0
    outcomes = []
    for bp_id in picked:
        item_bp = found.get(bp_id)
        if item_bp is None:
            outcomes.append((_("Blueprint not found"), None))
            continue
        raw = (request.POST.get("qty-%d" % bp_id) or "").strip()
        q = _decimal_or_none(raw) if raw else Decimal("1")
        if q is None or q <= 0:
            outcomes.append((_("Enter more than zero"), None))
        elif item_bp.fractional(q):
            outcomes.append((_("Whole numbers only"), None))
        elif bp_id in taken:
            outcomes.append((_("Already on the list"), None))
        else:
            pos += 1
            BlueprintMaterial.objects.create(assembly_blueprint=blueprint, item_blueprint=item_bp, qty=q,
                                             position=pos)
            taken.add(bp_id)
            log_activity(blueprint, Verb.EDITED, "asks_for_added", target=item_bp, n=item_bp.name)
            outcomes.append((None, _("%(name)s added") % {"name": item_bp.name}))
    _toast_batch(request, outcomes,
                 lambda n: ngettext("%(n)d blueprint added", "%(n)d blueprints added", n) % {"n": n},
                 lambda n: ngettext("%(n)d blueprint not added", "%(n)d blueprints not added", n) % {"n": n})
    return redirect("inventory:assembly_blueprint_items", pk=pk)


@login_required
@require_POST
def assembly_blueprint_update_material(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    m = blueprint.materials.filter(pk=request.POST.get("line_id") or 0).first()
    if m is None:
        fail(request, _("Row not found"))
        return redirect("inventory:assembly_blueprint_items", pk=pk)
    try:
        q = Decimal(str(request.POST.get("qty")).strip())
    except (InvalidOperation, AttributeError, TypeError):
        q = None
    if q is None or q <= 0:
        fail(request, _("Enter more than zero"))
    elif m.item_blueprint_id and m.item_blueprint.fractional(q):
        fail(request, _("Whole numbers only"))
    else:
        m.qty = q
        m.save()
        ok(request, _("Quantity saved"))
    return redirect("inventory:assembly_blueprint_items", pk=pk)


@login_required
@require_POST
def assembly_blueprint_remove_material(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    picked = [int(v) for v in _picked(request) if v.isdigit()]
    if not picked:
        fail(request, _("Nothing selected"))
        return redirect("inventory:assembly_blueprint_items", pk=pk)
    lines = blueprint.materials.in_bulk(picked)
    outcomes = []
    for line_id in picked:
        m = lines.get(line_id)
        if m is None:
            outcomes.append((_("Row not found"), None))
            continue
        name = m.target_name
        m.delete()
        log_activity(blueprint, Verb.EDITED, "asks_for_removed", target=m.item_blueprint, n=name)
        outcomes.append((None, _("%(name)s removed") % {"name": name}))
    _toast_batch(request, outcomes,
                 lambda n: ngettext("%(n)d blueprint removed", "%(n)d blueprints removed", n) % {"n": n},
                 lambda n: ngettext("%(n)d blueprint not removed", "%(n)d blueprints not removed", n)
                 % {"n": n})
    return redirect("inventory:assembly_blueprint_items", pk=pk)


def _assembly_blueprint_rows():
    return AssemblyBlueprint.objects.annotate(
        in_use=Exists(Assembly.objects.filter(blueprint=OuterRef("pk"))),
    )


def _assembly_blueprint_options(stock):
    group = _("Available to build")
    keys = {pk: _build_stock_key(bp, can) for pk, (bp, can) in stock.items()}

    def having(key):
        return Q(pk__in=[pk for pk, k in keys.items() if k == key])

    return [{**o, "group": group, "q": having(o["key"])} for o in _min_options()]


# The labels under a heading that already says what is counted, so they also fit In stock.
def _min_options():
    return [{"key": "in_stock", "label": _("Enough")},
            {"key": "below_min", "label": _("Not enough")},
            {"key": "out_of_stock", "label": _("None")},
            {"key": "no_min", "label": _("Min. not set")}]


def _assembly_blueprint_bar(rows, options):
    return _keyed_bar(rows, _("Blueprints"), options, [
        (("in_stock",), _("Enough available to build")),
        (("below_min",), _("Not enough available to build")),
        (("out_of_stock",), _("None available to build")),
        (("no_min",), _("Min. available to build not set"))])


@login_required
def assembly_blueprint_list(request):
    _recall(request, "assembly_blueprint")
    q = (request.GET.get("q") or "").strip()
    qs = _assembly_blueprint_rows().select_related("created_by", "updated_by").annotate(
        material_count=Count("materials", filter=Q(materials__deleted_at__isnull=True), distinct=True),
        assembly_count=Count("assemblies", filter=Q(assemblies__deleted_at__isnull=True), distinct=True),
    )
    if q:
        # No search_text: these rows hold field definitions, not values.
        qs = qs.filter(_text_search_q(q, ["name", "note"]))
    cols = _column_context(request, columns.assembly_blueprint(SystemSettings.load().currency_symbol),
                           table="assembly_blueprint")
    filters = _row_filters(request)
    if filters["condition"] is not None:
        qs = qs.filter(filters["condition"])
    stock = _build_stock()
    options = _assembly_blueprint_options(stock)
    checked = set(_checked(request, "states", [o["key"] for o in options], _defaults(options),
                           "assembly_blueprint"))
    counted = qs
    narrow = _narrowing(options, checked)
    if narrow is not None:
        qs = qs.filter(narrow)

    # Sorted in Python: the costing figures come from _costing_rows, so no SQL can sort them.
    rows = _sorted(request, qs, cols, python_keys={
        "cost": lambda b: _blueprint_cost_key(b, "cost_one"),
        "buildable": lambda b: stock[b.pk][1] if b.material_count else None,
        "suppliers": lambda b: _blueprint_cost_key(b, "supplier_count"),
    })
    page_obj = _attach_blueprint_costs(_paginate(request, rows, "assembly_blueprint"))
    for b in page_obj:
        b.stock_state = _build_stock_key(*stock[b.pk])
    ctx = {"page_obj": page_obj,
           "bar": _info_bar(request, _assembly_blueprint_bar(counted, options),
                            AssemblyBlueprint.objects.count(), page_obj.paginator.count, options),
           "q": q,
           "status_options": options,
           "status_initial": {o["key"]: o["key"] in checked for o in options},
           **cols, **_filter_ctx(filters), **_section("assembly"),
           **_list_tabs(request, "assembly", "blueprints"),
           **_import_button(request, "assemblyblueprint")}
    return render(request, "inventory/_assembly_blueprint_table.html" if request.htmx else "inventory/assembly_blueprint_list.html", ctx)


@login_required
def assembly_blueprint_create(request):
    return _assembly_blueprint_form(request, None)


@login_required
def assembly_blueprint_edit(request, pk):
    return _assembly_blueprint_form(request, get_object_or_404(AssemblyBlueprint, pk=pk))


@login_required
def assembly_blueprint_preview(request, pk):
    return _overview(request, "assemblyblueprint", pk)


@login_required
def assembly_blueprint_bom(request, pk):
    obj = get_object_or_404(AssemblyBlueprint, pk=pk)
    return render(request, "inventory/assembly_blueprint_bom.html", {
        "obj": obj,
        **_entity_page(obj, "bom"),
        "costing_url": reverse("inventory:assembly_blueprint_costing", args=[obj.pk]),
    })


@login_required
@require_POST
def assembly_blueprint_delete(request, pk):
    obj = get_object_or_404(AssemblyBlueprint, pk=pk)
    refused = _reject_blueprint_delete(request, obj, "inventory:assembly_blueprint_list")
    if refused is not None:
        return refused
    name = obj.name
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:assembly_blueprint_list")


# ---------------------------------------------------------------------------
# Buildability and costing
# ---------------------------------------------------------------------------

def _flatten_blueprint(blueprint, multiplier=Decimal("1")):
    acc = {}
    for m in blueprint.materials.all():
        acc[m.item_blueprint_id] = acc.get(m.item_blueprint_id, Decimal("0")) + m.qty * multiplier
    return acc


# The one definition of "In stock" on every table.
_FREE_STOCK = {"reserved": False, "faulty": False, "retired": False,
               "assembly__isnull": True, "assigned_location__warehouse": True}


def _free_stock(blueprints):
    blueprints = list(blueprints)

    # order_by() so Item.Meta.ordering can never join the GROUP BY.
    found = {r["blueprint_id"]: r for r in (
        Item.objects.filter(blueprint__in=[bp.id for bp in blueprints], **_FREE_STOCK)
        .order_by().values("blueprint_id").annotate(n=Count("pk"), s=Sum("quantity")))}
    stock = {}
    for bp in blueprints:
        r = found.get(bp.id)
        if r is None:
            stock[bp.id] = Decimal("0")
        else:
            stock[bp.id] = Decimal(r["n"]) if bp.is_individual else (r["s"] or Decimal("0"))
    return stock


def _available_stock(blueprint):
    return _free_stock([blueprint])[blueprint.id]


# A line stock has no entry for (a deleted blueprint) is skipped, as _costing_rows skips it.
def _can_build(per_build, stock):
    can = [int(stock[k] // q) if q > 0 else 0 for k, q in per_build.items() if k in stock]
    return min(can) if can else 0


def _buildable(blueprints):
    blueprints = list(blueprints)
    prefetch_related_objects(blueprints, "materials")
    flats = {bp.pk: _flatten_blueprint(bp) for bp in blueprints}
    stock = _free_stock(ItemBlueprint.objects.filter(pk__in={k for f in flats.values() for k in f}))
    return {pk: _can_build(flat, stock) for pk, flat in flats.items()}


def _build_stock():
    blueprints = list(AssemblyBlueprint.objects.all())
    can = _buildable(blueprints)
    return {bp.pk: (bp, can[bp.pk]) for bp in blueprints}


def _build_stock_key(blueprint, can):
    if blueprint.min_buildable is None:
        return "no_min"
    if not can:
        return "out_of_stock"
    if can < blueprint.min_buildable:
        return "below_min"
    return "in_stock"


# Every supplier's first tier is at 1, so an amount below 1 takes its price.
def _tier_price(blueprint_supplier, quantity):
    quantity = max(quantity, Decimal("1"))
    best = None
    for t in blueprint_supplier.price_tiers.all():
        if t.min_qty <= quantity and (best is None or t.min_qty > best.min_qty):
            best = t
    return best.unit_price if best else None


# Also the input's max attribute (max_n), so the box and the server's clamp agree.
_MAX_MAKE_N = 100000


def _costing_parts(ids):
    blueprints = ItemBlueprint.objects.filter(pk__in=ids).prefetch_related(
        "supplier_options__supplier", "supplier_options__price_tiers"
    )
    by_id = {bp.id: bp for bp in blueprints}
    return by_id, _free_stock(by_id.values())


# The one definition of every buildability and cost figure. Totals cover every line, never the page.
def _costing_rows(blueprint, n=1, parts=None):
    flat = _flatten_blueprint(blueprint, Decimal(n))
    rows = []
    total_cost = Decimal("0")
    cost_one = Decimal("0")
    cost_complete = True
    suppliers_used = {}
    lead_days = 0
    bottleneck = None
    by_id, free = parts or _costing_parts(flat)
    for bp_id, needed in flat.items():
        item_bp = by_id.get(bp_id)
        if item_bp is None:
            continue
        stock = free[bp_id]
        sel = item_bp.preferred_supplier
        unit_price = _tier_price(sel, needed) if sel else None
        line_cost = (unit_price * needed) if unit_price is not None else None

        # Priced or not: a missing price leaves the cost open, not the supplier to buy from.
        if sel:
            suppliers_used[sel.supplier_id] = sel.supplier.name
        if line_cost is None:
            cost_complete = False
        else:
            total_cost += line_cost

            # Priced at one build's quantities: a volume tier can make n builds cost less than n times this.
            needed_one = needed / Decimal(n)
            unit_one = _tier_price(sel, needed_one)
            if unit_one is not None:
                cost_one += unit_one * needed_one
        short = needed - stock
        if short > 0 and sel and sel.lead_time_days and sel.lead_time_days > lead_days:
            lead_days, bottleneck = sel.lead_time_days, item_bp.name
        free_for_order = max(stock - (item_bp.min_stock or Decimal("0")), Decimal("0"))
        rows.append({
            "blueprint": item_bp,
            "unit": "" if item_bp.is_individual else item_bp.unit,
            "needed": needed,
            "stock": stock,
            "short": short if short > 0 else Decimal("0"),

            # Min. stock is a reserve here as on the order list, though short and state keep the truth.
            "missing": max(needed - free_for_order, Decimal("0")),
            "state": "unavailable" if short > 0 else "available",
            "selected": sel,
            "supplier": sel.supplier.name if sel else "",
            "unit_price": unit_price,
            "line_cost": line_cost,
            "lead": sel.lead_time_days if sel else None,
            "code": sel.supplier_code if sel else None,
        })

    totals = {
        "total_cost": total_cost,
        "cost_one": cost_one,
        "cost_complete": cost_complete,

        # Divided back to ONE build: buildable is a fact about stock, not about the Make box.
        "buildable": _can_build({k: q / Decimal(n) for k, q in flat.items()}, free),
        "suppliers_used": sorted(suppliers_used.values()),
        "lead_days": lead_days,
        "bottleneck": bottleneck,
        "any_short": any(r["short"] > 0 for r in rows),
    }
    return rows, totals


def _attach_blueprint_costs(page):
    blueprints = list(page)
    prefetch_related_objects(blueprints, "materials")
    parts = _costing_parts({m.item_blueprint_id for bp in blueprints for m in bp.materials.all()})
    for bp in blueprints:
        _rows, totals = _costing_rows(bp, 1, parts)
        bp.cost_one = totals["cost_one"]
        bp.cost_complete = totals["cost_complete"]
        bp.buildable = totals["buildable"]
        bp.supplier_count = len(totals["suppliers_used"])
    return page


def _blueprint_cost_key(bp, attr):
    if not bp.material_count:
        return None
    _attach_blueprint_costs([bp])
    return getattr(bp, attr)


def _build_quantity(raw):
    if raw is None:
        return 1, None
    raw = str(raw).strip()

    # isascii() guards isdigit(), which accepts superscript digits that int() then refuses.
    if not (raw.isascii() and raw.isdigit() and int(raw) > 0):
        return 1, _("Enter a whole number, 1 or more")
    if int(raw) > _MAX_MAKE_N:
        return _MAX_MAKE_N, _("Max %(max)s at once") % {"max": qty(_MAX_MAKE_N)}
    return int(raw), None


@login_required
def assembly_blueprint_costing(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    raw_n = request.GET.get("n")

    # A box emptied to type a new number: no toast and no reset to 1 under the user's fingers.
    if raw_n == "" and request.htmx.trigger == "make-n":
        return HttpResponse(status=204)
    n, n_error = _build_quantity(raw_n)
    if n_error:
        fail(request, n_error)
    rows, totals, shown, cq, checked = _costing_shown(request, blueprint, n)
    options = _bom_options()
    keys = [o["key"] for o in options]
    cstates = ",".join(k for k in keys if k in checked)

    # No csize: the size is remembered server-side, and a stale one in a shared URL would be saved.
    costing_extra = "n=%d%s" % (n, "&cstates=%s" % cstates if checked != set(keys) else "")
    costing_url = reverse("inventory:assembly_blueprint_costing", args=[blueprint.pk])
    cols = _column_context(request, columns.costing(currency()), param="ccols", table="bom")
    text = columns.text_key
    shown = _sorted(request, shown, cols, param="csort", python_keys={
        "id": lambda r: r["blueprint"].pk,
        "name": lambda r: text(r["blueprint"].name),
        "unit": lambda r: text(r["unit"]),
        "needed": lambda r: r["needed"],
        "stock": lambda r: r["stock"],
        "supplier": lambda r: text(r["supplier"]),
        "code": lambda r: text(r["code"]),
        "unit_price": lambda r: r["unit_price"],
        "total": lambda r: r["line_cost"],
        "lead": lambda r: r["lead"],
    }, base=costing_url, target="#costing-region", extra=costing_extra, include="[name=cq]")
    cost_size = _page_size(request, "bom", "csize")
    ctx = {
        "obj": blueprint,
        **cols,
        "rows": _page(request, shown, cost_size, "cpage"),
        "n": n,
        "n_error": bool(n_error),
        "max_n": _MAX_MAKE_N,
        "cq": cq,
        **totals,
        "line_total": len(rows),
        "status_options": options,
        "status_initial": {k: (k in checked) for k in keys},

        # Always the full list: sent back, an empty value means "none", unlike an absent one in a URL.
        "cstates": cstates,
        "costing_extra": costing_extra,
        "costing_url": costing_url,
        "suppliers_csv_url": "%s?%s" % (reverse("inventory:assembly_blueprint_suppliers_csv", args=[blueprint.pk]),
                                        urlencode({"n": n, "cq": cq, "cstates": cstates})),
        "orders_zip_url": reverse("inventory:assembly_blueprint_orders_zip", args=[blueprint.pk]),
        "suppliers_restricted": not request.user.can_view("partners"),
    }
    return render(request, "inventory/_blueprint_costing.html", ctx)


# The rows the tab shows, so its two downloads hold what the table does.
def _costing_shown(request, blueprint, n):
    rows, totals = _costing_rows(blueprint, n)
    _recall(request, "bom", search="cq", sort="csort", dates=False)
    cq = (request.GET.get("cq") or "").strip()
    keys = [o["key"] for o in _bom_options()]
    checked = set(_checked(request, "cstates", keys, keys, "bom"))
    shown = [r for r in rows
             if ("individual" if r["blueprint"].is_individual else "lot") in checked
             and r["state"] in checked
             and (not cq or _order_match(r, cq))]
    return rows, totals, shown, cq, checked


# ---------------------------------------------------------------------------
# Supplier downloads
# ---------------------------------------------------------------------------

def _suppliers_csv(request, rows, stem):
    buys = {}
    for r in rows:
        if r["selected"] is not None:
            buys.setdefault(r["selected"].supplier, []).append(r["blueprint"].name)

    # Security: a name is shown to anyone, a partner's details only with Partners View.
    details = request.user.can_view("partners")
    schema = FieldSchema.fields_for(Partner) if details else []
    out = [[_("Supplier")] + [o["label"] for o in custom_fields.column_options(schema)]
           + ([_("Note")] if details else []) + [_("Item blueprints")]]
    for supplier in sorted(buys, key=lambda s: s.name.lower()):
        out.append([supplier.name]
                   + [f["value"] for f in custom_fields.value_facts(schema, supplier.field_values)]
                   + ([supplier.note] if details else []) + ["; ".join(sorted(buys[supplier]))])
    return export.rows_response(out, "%s-suppliers.csv" % stem)


# Security: a file is named by slugify, so a supplier's name can never put a path into the zip.
def _order_file_names(suppliers):
    nobody = slugify(_("No supplier"))
    names, used = {None: nobody}, {nobody}
    for s in sorted((s for s in suppliers if s is not None), key=lambda s: (s.name.lower(), s.pk)):
        name = slugify(s.name) or "supplier"
        while name in used:
            name = "%s-%d" % (name, s.pk)
        used.add(name)
        names[s] = name
    return names


def _orders_zip(lines, stem):
    labels = {c["key"]: c["label"] for c in columns.order_list(currency())}
    head = [labels[k] for k in ("code", "name", "unit", "to_order", "unit_price", "total", "lead")]
    groups = {}
    for bp, sel, amount in lines:
        groups.setdefault(sel.supplier if sel else None, []).append((bp, sel, amount))
    names = _order_file_names(groups)
    files = []
    for supplier in sorted(groups, key=lambda s: (s is None, names[s])):
        rows = [head]
        for bp, sel, amount in sorted(groups[supplier], key=lambda t: columns.text_key(t[0].name)):
            unit_price = _tier_price(sel, amount) if sel else None
            lead_days = sel.lead_time_days if sel else None
            rows.append([
                sel.supplier_code if sel else "", bp.name, "" if bp.is_individual else bp.unit, qty(amount),
                money(unit_price), money(unit_price * amount if unit_price is not None else None),
                "" if lead_days is None else lead_days])
        files.append((names[supplier], rows))
    return export.zip_response(files, "%s-orders.zip" % stem)


@login_required
def assembly_blueprint_suppliers_csv(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    n, _error = _build_quantity(request.GET.get("n"))
    shown = _costing_shown(request, blueprint, n)[2]
    return _suppliers_csv(request, shown, slugify(blueprint.name) or "blueprint")


@login_required
def assembly_blueprint_orders_zip(request, pk):
    blueprint = get_object_or_404(AssemblyBlueprint, pk=pk)
    n, _error = _build_quantity(request.GET.get("n"))
    shown = _costing_shown(request, blueprint, n)[2]
    amount = "needed" if request.GET.get("items") == "all" else "missing"
    lines = [(r["blueprint"], r["selected"], r[amount]) for r in shown if r[amount] > 0]
    if not lines:
        fail(request, _("Nothing to download"))
        return redirect("inventory:assembly_blueprint_bom", pk=blueprint.pk)
    return _orders_zip(lines, slugify(blueprint.name) or "blueprint")


# ---------------------------------------------------------------------------
# Invoices and purchasing
# ---------------------------------------------------------------------------

# The groups' keys never overlap, as they share one states CSV.
# Files reads a has_file annotation: the Exists itself breaks inside the bar's aggregate, which wraps the query.
def _invoice_status_options():
    kind, payment, delivery, files = _("Type"), _("Payment"), _("Delivery"), _("Files")
    return ([{"key": k, "label": label, "group": kind, "q": Q(type=k)}
             for k, label in Invoice.Type.choices]
            + [{"key": k, "label": label, "group": payment, "q": Q(payment=k)}
               for k, label in Invoice.Payment.choices]
            + [{"key": k, "label": label, "group": delivery, "q": Q(delivery=k)}
               for k, label in Invoice.Delivery.choices]
            + [{"key": "has_file", "label": _("Has a file or image"), "group": files, "plain": True,
                "q": Q(has_file=True)},
               {"key": "no_file", "label": _("No file or image"), "group": files, "plain": True,
                "q": Q(has_file=False)}])


def _choice_rank(field, values):
    return Case(*[When(**{field: key}, then=Value(rank)) for rank, key in enumerate(values)],
                default=Value(len(values)), output_field=IntegerField())


# The one definition of "has a file": a PDF on Files or a photo on Gallery, either one.
def _invoice_has_file_q():
    return (Exists(Attachment.objects.filter(entity_type="invoice", entity_id=OuterRef("pk")))
            | Exists(GalleryImage.objects.filter(entity_type="invoice", entity_id=OuterRef("pk"))))


# A line's line_total in SQL, an unpriced line counting as nothing.
_LINE_TOTAL = Coalesce(F("qty") * F("unit_price"), Value(Decimal("0")),
                       output_field=DecimalField(max_digits=14, decimal_places=2))


def _invoice_base_qs():
    return (
        Invoice.objects.select_related("supplier", "customer", "created_by", "updated_by")
        .annotate(
            line_count=Count("lines", filter=Q(lines__deleted_at__isnull=True), distinct=True),
            has_file=_invoice_has_file_q(),

            # A subquery: a second aggregate beside Count("lines") would multiply both.
            sort_total=Coalesce(
                Subquery(
                    InvoiceLine.objects.filter(invoice=OuterRef("pk"), deleted_at__isnull=True)
                    .values("invoice")
                    .annotate(s=Sum(_LINE_TOTAL))
                    .values("s")[:1],
                    output_field=DecimalField(max_digits=14, decimal_places=2),
                ),
                Value(Decimal("0")),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            ),
            sort_payment=_choice_rank("payment", Invoice.Payment.values),
            sort_delivery=_choice_rank("delivery", Invoice.Delivery.values),
        )
    )


def _invoice_bar(rows):
    options = _invoice_status_options()
    return _keyed_bar(rows, _("Invoices"), options, [((o["key"],), o["label"]) for o in options])


def _invoice_totals(rows):
    T = Invoice.Type
    n = InvoiceLine.objects.filter(invoice__in=rows.values("pk")).aggregate(
        bought=Sum(_LINE_TOTAL, filter=Q(invoice__type=T.PURCHASE)),
        sold=Sum(_LINE_TOTAL, filter=Q(invoice__type=T.SALE)))
    return [_fact(_("Total bought (filtered)"), price(n["bought"] or Decimal("0")), total=True),
            _fact(_("Total sold (filtered)"), price(n["sold"] or Decimal("0")), total=True)]


# A kind with no line is missing, not 0, and an unpriced line counts as nothing.
def _invoice_sums(invoice):
    sums = {}
    for ln in invoice.lines.all():
        sums[ln.kind] = sums.get(ln.kind, Decimal("0")) + (ln.line_total or Decimal("0"))
    return sums


# Shipping and VAT get their own rows only on an invoice that has them.
def _invoice_total_rows(invoice):
    sums = _invoice_sums(invoice)
    total = sum(sums.values(), Decimal("0"))
    split = [(label, sums[kind]) for kind, label in ((InvoiceLine.Kind.SHIPPING, _("Shipping")),
                                                      (InvoiceLine.Kind.VAT, _("VAT")))
             if kind in sums]
    if split:
        base = total - sum((amount for _label, amount in split), Decimal("0"))
        split = [(_("Subtotal"), base), *split]
    return [_rec_text(label, price(amount)) for label, amount in [*split, (_("Total"), total)]]


def _invoice_lines_bar(invoice):
    sums = _invoice_sums(invoice)
    K = InvoiceLine.Kind
    total = sum(sums.values(), Decimal("0"))
    other = [(_("Non-stock item value"), sums.get(K.NONSTOCK, Decimal("0"))),
             (_("Shipping"), sums.get(K.SHIPPING, Decimal("0"))),
             (_("VAT"), sums.get(K.VAT, Decimal("0")))]
    stock = total - sum((amount for _label, amount in other), Decimal("0"))
    return {"buttons": [],
            "facts": [_fact(label, price(amount)) for label, amount in [(_("Stock item value"), stock), *other]]
            + [_fact(_("Total"), price(total), total=True)]}


def _invoice_search_q(q):
    # Lines through Exists, never a join: one invoice per matching line would break line_count and the pager.
    return _text_search_q(q, ["name", "note", "search_text", "supplier__name", "customer__name"]) | Exists(
        InvoiceLine.objects.filter(invoice=OuterRef("pk")).filter(
            _text_search_q(q, ["text", "blueprint__name"])))


@login_required
def invoice_list(request):
    _recall(request, "invoice")
    q = (request.GET.get("q") or "").strip()
    qs = _invoice_base_qs()
    if q:
        qs = qs.filter(_invoice_search_q(q))

    # The custom-field boxes ride the same states CSV; their cf:<field>:<n> keys tell the halves apart.
    schema = FieldSchema.fields_for(Invoice)
    options = _invoice_status_options()
    cf_groups = custom_fields.filter_options(
        schema, custom_fields.used_values(Invoice.objects.values_list("field_values", flat=True),
                                          custom_fields.value_keys(schema)))
    keys = [o["key"] for o in options] + [k for g in cf_groups
                                          for k in [g["on_key"]] + [o["key"] for o in g["options"]]]

    # The halves default opposite ways: all statuses ticked is no opinion, and so is no custom-field tick.
    checked = set(_checked(request, "states", keys, _defaults(options), "invoice",
                           _cf_stable(cf_groups)))
    filtering = checked != set(_defaults(options))
    cf_cond = _cf_filter_condition(cf_groups, checked)
    if cf_cond is not None:
        qs = qs.filter(cf_cond)

    # Its own date list, so a new default date group elsewhere has to be added here too.
    filters = _row_filters(request, dates=[("date", _("Invoice date")),
                                           ("created_at", _("Created on")),
                                           ("updated_at", _("Edited on"))])
    if filters["condition"] is not None:
        qs = qs.filter(filters["condition"])
    counted = qs
    narrow = _narrowing(options, checked)
    if narrow is not None:
        qs = qs.filter(narrow)

    cols = _column_context(request, columns.invoice(SystemSettings.load().currency_symbol),
                           custom_fields.column_options(schema), table="invoice")
    qs = _sorted(request, qs, cols)
    page_obj = _paginate(request, qs, "invoice")
    _attach_cf_cells(page_obj, cols["extra_columns"], lambda _o: schema)

    ctx = {
        "page_obj": page_obj,
        "q": q,
        "bar": _info_bar(request, _invoice_bar(counted) + _invoice_totals(qs),
                         Invoice.objects.count(), page_obj.paginator.count, options),
        "status_options": options,
        "cf_filters": cf_groups,
        "status_initial": {k: (k in checked) for k in keys},
        "states": ",".join(k for k in keys if k in checked) if filtering else "",
        "bulk_zip_url": reverse("inventory:invoice_bulk_zip"),
        "bulk_edit_url": reverse("inventory:invoice_bulk_edit_form"),
        **_import_button(request, "invoice"),

        # Named, not **filters: that dict also carries the Q object.
        "dates": filters["dates"],

        # Also puts show_columns in context, without which the list renders no column picker.
        **cols,
        **_section("invoice"),
    }
    return render(request,
                  "inventory/_invoice_table.html" if request.htmx else "inventory/invoice_list.html",
                  ctx)


@login_required
def invoice_preview(request, pk):
    return _overview(request, "invoice", pk)


@login_required
def invoice_create(request):
    form = InvoiceForm(request.POST or None, request.FILES or None,
                       initial=_duplicate_initial(request, Invoice, ["type", "supplier", "customer",
                                                                     "assigned_location", "assigned_user", "note"]))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.display_name})
        return _hx_redirect(request, "inventory:invoice_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/entity_form.html",
                  {"form": form, "instance": None, "title": _("New invoice"),
                   **_section("invoice")})


@login_required
def invoice_edit(request, pk):
    obj = get_object_or_404(Invoice, pk=pk)
    form = InvoiceForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/entity_form.html",
                  {"form": form, "instance": obj, "title": _("Edit invoice"),
                   **_entity_page(obj, "edit"), "next": _next_url(request)})


# The stock it bought stays: deleting the paperwork is not returning the goods.
@login_required
@require_POST
def invoice_delete(request, pk):
    obj = get_object_or_404(Invoice, pk=pk)
    name = obj.display_name
    for line in obj.lines.all():
        _unlink_invoice_line(line)
        line.delete()
    log_activity(obj, Verb.DELETED, "deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, "inventory:invoice_list")


@login_required
@require_POST
def invoice_bulk_delete(request):
    ids = {
        int(sid)
        for kind, _sep, sid in (t.partition(":") for t in request.POST.getlist("sel"))
        if kind == "invoice" and sid.isdigit()
    }
    deleted = 0
    rows = list(Invoice.objects.filter(pk__in=ids).prefetch_related("lines"))

    # One batch per click, the lines included, even for a single row.
    batch = _delete_batch()
    for obj in rows:
        for line in obj.lines.all():
            _unlink_invoice_line(line)
            line.delete(batch=batch)
        log_activity(obj, Verb.DELETED, "deleted")
        obj.delete(batch=batch)
        deleted += 1
    if not deleted:
        fail(request, _("Nothing selected"))
    elif deleted == 1:
        ok(request, _("%(name)s deleted") % {"name": rows[0].display_name})
    else:
        ok(request, ngettext("%(n)d invoice deleted", "%(n)d invoices deleted", deleted) % {"n": deleted})
    return _hx_redirect(request, "inventory:invoice_list")


@login_required
@perms.require("invoices", perms.Level.EDIT)
def invoice_bulk_edit_form(request):
    invoices = list(Invoice.objects.select_related("supplier")
                    .filter(pk__in=_bulk_ids(request.GET.getlist("sel"), "invoice"))
                    .order_by("-id"))
    if not invoices:
        return HttpResponse("")

    # The whole definitions, never column_options: the POST coerces and checks unique from them.
    cf_fields = FieldSchema.fields_for(Invoice)
    return render(request, "inventory/_invoice_bulk_edit_modal.html", {
        "action": reverse("inventory:invoice_bulk_edit"),
        "tokens": [f"invoice:{inv.pk}" for inv in invoices],
        "sub": ngettext("This edit affects %(n)d invoice.", "This edit affects %(n)d invoices.", len(invoices))
        % {"n": len(invoices)},
        "single": len(invoices) == 1,
        **_bulk_images(invoices),
        "suppliers": choices.ordered(Partner.objects.filter(role__in=Partner.SUPPLIERS)),
        "customers": choices.ordered(Customer.objects.all()),
        "payments": Invoice.Payment.choices,
        "deliveries": Invoice.Delivery.choices,
        "cf_fields": cf_fields,
    })


@login_required
@perms.require("invoices", perms.Level.EDIT)
@require_POST
def invoice_bulk_edit(request):
    invoices = list(Invoice.objects.select_related("supplier")
                    .filter(pk__in=_bulk_ids(request.POST.getlist("sel"), "invoice")))
    if not invoices:
        fail(request, _("Nothing selected"))
        return _back(request)
    cf_fields = FieldSchema.fields_for(Invoice)
    picked = _bulk_picked(request, ["image", "supplier", "customer", "date", "payment", "delivery", "note"]
                          + (["name"] if len(invoices) == 1 else []), cf_fields)
    if not picked:
        fail(request, _("No field ticked"))
        return _back(request)
    name = None
    if "name" in picked:
        name, why = _bulk_name(request, invoices[0])
        if why:
            _bulk_refuse(request, why)
            return _back(request)

    supplier = None
    if "supplier" in picked:
        if any(inv.is_sale for inv in invoices):
            _bulk_refuse(request, _("A sale has no supplier. Select purchases only."))
            return _back(request)
        sid = request.POST.get("supplier") or ""
        supplier = (Partner.objects.filter(pk=sid, role__in=Partner.SUPPLIERS).first()
                    if sid.isdigit() else None)
        if supplier is None:
            _bulk_refuse(request, _("Choose a supplier."))
            return _back(request)
    customer = None
    if "customer" in picked:
        if not all(inv.is_sale for inv in invoices):
            _bulk_refuse(request, _("A purchase has no customer. Select sales only."))
            return _back(request)
        cid = request.POST.get("customer") or ""
        customer = Customer.objects.filter(pk=cid).first() if cid.isdigit() else None
        if customer is None:
            _bulk_refuse(request, _("Choose a customer."))
            return _back(request)
    date = None
    if "date" in picked:
        try:
            date = datetime.date.fromisoformat((request.POST.get("date") or "").strip())
        except ValueError:
            _bulk_refuse(request, _("Type a date."))
            return _back(request)
    payment = request.POST.get("payment") or ""
    if "payment" in picked and payment not in Invoice.Payment.values:
        _bulk_refuse(request, _("Choose a payment."))
        return _back(request)
    delivery = request.POST.get("delivery") or ""
    if "delivery" in picked and delivery not in Invoice.Delivery.values:
        _bulk_refuse(request, _("Choose a delivery."))
        return _back(request)
    cf_error = _bulk_cf_values(request, cf_fields, picked, invoices)
    if cf_error:
        _bulk_refuse(request, cf_error)
        return _back(request)
    note = request.POST.get("note") or ""
    image = None
    if "image" in picked:
        image, why = _bulk_image(request, invoices)
        if why:
            _bulk_refuse(request, why)
            return _back(request)

    changed = 0
    field_labels = {"supplier": gettext_noop("Supplier"), "customer": gettext_noop("Customer"),
                    "date": gettext_noop("Date"),
                    "payment": gettext_noop("Payment"), "delivery": gettext_noop("Delivery"),
                    "note": gettext_noop("Note")}
    for inv in invoices:
        moved = []
        if "name" in picked and _bulk_name_moves(inv, name):
            inv.name = name
            moved.append(gettext_noop("Name"))
        if image is not None and (inv.image.name or "") != image:
            inv.image = image or None
            moved.append(gettext_noop("Thumbnail"))
        if "supplier" in picked and inv.supplier_id != supplier.pk:
            inv.supplier = supplier
            moved.append(field_labels["supplier"])
        if "customer" in picked and inv.customer_id != customer.pk:
            inv.customer = customer
            moved.append(field_labels["customer"])
        if "date" in picked and inv.date != date:
            inv.date = date
            moved.append(field_labels["date"])
        if "payment" in picked and inv.payment != payment:
            inv.payment = payment
            moved.append(field_labels["payment"])
        if "delivery" in picked and inv.delivery != delivery:
            inv.delivery = delivery
            moved.append(field_labels["delivery"])
        if "note" in picked and _field_value_differs(inv.note, note):
            inv.note = note
            moved.append(field_labels["note"])
        moved += _bulk_cf_apply(inv, cf_fields, picked)
        if not moved:
            continue
        inv.save()
        log_activity(inv, Verb.EDITED, "edited", **_bulk_params(moved, []))
        changed += 1
    _bulk_report(request, changed)
    return _back(request)


# ---------------------------------------------------------------------------
# Invoice lines
# ---------------------------------------------------------------------------

# One item names its line; several of one blueprint keep the blueprint's name.
def _line_matches(row, ql):
    return ql in row["line"].label.lower()


def _invoice_lines(invoice):
    return invoice.lines.select_related("blueprint", "assembly_blueprint")


def _invoice_label_items(invoice):
    return Item.objects.filter(
        invoice_line__invoice=invoice, invoice_line__deleted_at__isnull=True,
        blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL,
    ).order_by("invoice_line__position", "invoice_line__id", "pk")


@login_required
def invoice_labels(request, pk):
    return _label_modal(request, _item_tokens(_invoice_label_items(get_object_or_404(Invoice, pk=pk))))


# Without a blueprint, a stock line falls back to doc: there is no icons/lucide/existing.html.
_LINE_ICONS = {InvoiceLine.Kind.NONSTOCK: "icons/lucide/nonstock.html", InvoiceLine.Kind.SHIPPING: "icons/lucide/shipping.html",
               InvoiceLine.Kind.VAT: "icons/lucide/vat.html"}


def _line_stock(line):
    if line.kind in (InvoiceLine.Kind.NONSTOCK, InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT):
        return "other"
    if line.pending:
        return "pending"
    return "created" if line.kind == InvoiceLine.Kind.NEW else "linked"


def _line_rows(invoice):
    stock_labels = {o["key"]: o["label"] for o in _line_stock_options()}
    rows = []
    for n, line in enumerate(_invoice_lines(invoice), 1):
        stock = _line_stock(line)
        if line.blueprint:
            icon, tip = line.blueprint.kind_icon, line.blueprint.kind_label
        elif line.assembly_blueprint:
            icon, tip = "icons/lucide/assembly.html", _("Assembly")
        else:
            icon, tip = _LINE_ICONS.get(line.kind, "icons/lucide/doc.html"), line.get_kind_display()
        rows.append({
            "line": line,
            "n": n,
            "icon": icon,
            "icon_tip": tip,
            "total": line.line_total,

            # A created or linked line's quantity is what stock holds, so editing it would contradict stock.
            "qty_editable": line.kind == InvoiceLine.Kind.NONSTOCK or line.pending,
            "qty_fixed": line.kind in (InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT),
            "price_calculated": line.vat_rate is not None,
            "stock": stock, "stock_label": stock_labels[stock],
        })
    return rows


# This path bypasses the form, so the rule that a lot sits in a warehouse is enforced here.
def _invoice_default_location(warehouse_only):
    loc = SystemSettings.load().default_item_location
    if not warehouse_only:
        return loc
    if loc is not None and loc.warehouse:
        return loc
    return Location.objects.filter(warehouse=True).first()


def _unlink_invoice_line(line):
    line.items.update(invoice_line=None)
    line.sold_items.update(sale_line=None)
    line.sold_assemblies.update(sale_line=None)
    if line.lot_item_id:
        line.lot_item = None
        line.save(update_fields=["lot_item", "updated_at"])


# Oldest first, so repeated top-ups always land on the same pile.
def _default_lot(bp, location=None):
    location = location or _invoice_default_location(warehouse_only=True)
    return Item.objects.filter(blueprint=bp, assigned_location=location).order_by("pk").first()


# Per pile, as _stock_annotations is per blueprint. In invoices counts Create lines too: they topped up this pile.
def _lot_piles():
    def summed(qs, path, field):
        return Coalesce(Subquery(qs.filter(**{path: OuterRef("pk")}).order_by().values(path)
                                 .annotate(v=Sum(field)).values("v")[:1]),
                        Value(Decimal("0")), output_field=DecimalField())

    on_hand = Coalesce("quantity", Value(Decimal("0")), output_field=DecimalField())
    return Item.objects.filter(blueprint__tracking=ItemBlueprint.Tracking.LOT).annotate(
        total=on_hand + summed(ItemPlacement.objects.all(), "item", "quantity"),
        stock=Case(When(Q(**_FREE_STOCK), then=on_hand), default=Value(Decimal("0")),
                   output_field=DecimalField()),
        # Purchases only: a sale's line names the lot it took from, which is no part of what came in.
        invoiced=summed(InvoiceLine.objects.filter(invoice__type=Invoice.Type.PURCHASE), "lot_item", "qty"),
    ).annotate(room=F("total") - F("invoiced"))


def _lot_candidates(q):
    qs = _lot_piles().filter(room__gt=0)
    if q:
        qs = qs.filter(_item_search_q(q))
    return qs.select_related("blueprint", "blueprint__category").order_by("-id")


def _lot_room_left(pile):
    return _("Only %(room)s %(unit)s left to invoice") % {
        "room": qty(max(pile.room, Decimal("0"))), "unit": pile.blueprint.unit}


def _line_taken(kind):
    if kind == InvoiceLine.Kind.SHIPPING:
        return _("Already has shipping")
    return _("Already has VAT")


# Once per line: pending goes off with the mint, so a second Create pending items cannot mint it again.
def _create_stock(line):
    bp, invoice = line.blueprint, line.invoice
    amount = line.qty or Decimal("0")

    # A location deleted since the add is not a place to put stock.
    loc = line.location if line.location_id and line.location.deleted_at is None else None
    made = []
    if bp.is_individual:
        loc = loc or _invoice_default_location(warehouse_only=False)
        for _n in range(max(int(amount), 0)):
            item = Item.objects.create(blueprint=bp, assigned_location=loc, invoice_line=line)
            _log_created(item, "from_invoice", target=invoice, inv=invoice.display_name)
            made.append(item)
    else:
        loc = loc if loc is not None and loc.warehouse else _invoice_default_location(warehouse_only=True)
        lot = _default_lot(bp, loc)
        if lot is None:
            lot = Item.objects.create(blueprint=bp, quantity=amount, assigned_location=loc)
            _log_created(lot, "from_invoice_qty", target=invoice, inv=invoice.display_name,
                         qty=plain_qty(lot.quantity), unit=bp.unit)
        else:
            lot.quantity = (lot.quantity or Decimal("0")) + amount
            lot.save(update_fields=["quantity", "updated_at"])
            log_activity(lot, Verb.EDITED, "received", target=invoice, qty=plain_qty(amount), unit=bp.unit,
                         inv=invoice.display_name, total=plain_qty(lot.quantity))
        line.lot_item = lot
    line.pending = False
    line.save(update_fields=["pending", "lot_item", "updated_at"])
    log_activity(invoice, Verb.EDITED, "stock_created", what=line.label)
    return made


# amount and linked are what THIS add brought: after a merge, line.qty is the running total.
def _log_linked(line, amount, linked, pile):
    invoice = line.invoice
    inv = invoice.display_name
    if pile is not None:
        log_activity(pile, Verb.EDITED, "linked_qty", target=invoice, qty=plain_qty(amount),
                     unit=line.blueprint.unit, inv=inv)
    for item in Item.objects.filter(pk__in=linked or []):
        log_activity(item, Verb.EDITED, "linked", target=invoice, inv=inv)


# Individual stock only: a lot is linked by amount, from _lot_candidates.
def _line_candidates(invoice, q):
    qs = Item.objects.filter(invoice_line__isnull=True, blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL)
    if q:
        qs = qs.filter(_item_search_q(q))
    return qs.select_related("blueprint", "blueprint__category", "assigned_location", "assigned_user", "assembly",
                             "assembly__assigned_location",
                             "assembly__assigned_user").annotate(
        sort_assigned=_sort_assigned()).order_by("-id")


# What a sale can take of individual stock: not sold yet, and not inside an assembly, which is sold whole.
def _sale_candidates(q):
    qs = Item.objects.filter(sale_line__isnull=True, assembly__isnull=True,
                             blueprint__tracking=ItemBlueprint.Tracking.INDIVIDUAL)
    if q:
        qs = qs.filter(_item_search_q(q))
    return qs.select_related("blueprint", "blueprint__category", "assigned_location", "assigned_user").annotate(
        sort_assigned=_sort_assigned()).order_by("-id")


# A lot sells from what it holds in free stock.
def _sale_lots(q):
    qs = _lot_piles().filter(stock__gt=0)
    if q:
        qs = qs.filter(_item_search_q(q))
    return qs.select_related("blueprint", "blueprint__category").order_by("-id")


def _sale_assemblies(q):
    qs = Assembly.objects.filter(status=Assembly.Status.COMPLETED, sale_line__isnull=True)
    if q:
        qs = qs.filter(_assembly_search_q(q))
    return qs.select_related("blueprint", "customer", "assigned_location", "assigned_user").annotate(
        sort_assigned=Coalesce("assigned_location__name", "assigned_user__email",
                               output_field=TextField())).order_by("-id")


def _unsellable(item):
    if item.sale_line_id:
        return _("%(item)s is already sold.") % {"item": item.display_name}
    return _("%(item)s is in an assembly, which is sold whole.") % {"item": item.display_name}


# Sold stock leaves: a lot gives up the amount, a unit or an assembly goes to the customer at the sale's place.
# An assembly's members follow it, as they always take their place and customer from it.
def _sell(line, picked, pile, amount):
    invoice = line.invoice
    if pile is not None:
        pile.quantity = (pile.quantity or Decimal("0")) - amount
        pile.save(update_fields=["quantity", "updated_at"])
        log_activity(pile, Verb.EDITED, "sold_qty", target=invoice, qty=plain_qty(amount),
                     unit=pile.blueprint.unit, inv=invoice.display_name)
        return
    place = _sale_place(invoice)
    loc = place if isinstance(place, Location) else None
    for obj in (Assembly if line.assembly_blueprint_id else Item).objects.filter(pk__in=picked):
        before = _place(obj)
        obj.sale_line, obj.customer, obj.due_date = line, invoice.customer, None
        obj.assigned_location, obj.assigned_user = loc, None if loc else place
        obj.save()
        log_activity(obj, Verb.EDITED, "sold", target=invoice, inv=invoice.display_name)
        if _place(obj) != before:
            _log_move(obj, before)


# Suppliers through Exists, never a join: a join fans rows out and bypasses the soft-delete manager.
def _blueprint_search_q(q):
    cond = _text_search_q(q, ["name", "note", "category__name", "manufacturer__name"])
    return cond | Exists(BlueprintSupplier.objects.filter(
        blueprint=OuterRef("pk"), supplier__name__icontains=q))


# One unit's price before any quantity discount, from the same supplier _invoice_option picks.
def _base_price(blueprint, invoice):
    option = (BlueprintSupplier.objects.filter(blueprint=OuterRef(OuterRef(blueprint)))
              .order_by(Case(When(supplier_id=invoice.supplier_id, then=Value(0)), default=Value(1)),
                        "position", "id").values("pk")[:1])
    return Subquery(PriceTier.objects.filter(blueprint_supplier=Subquery(option))
                    .order_by("min_qty").values("unit_price")[:1])


def _line_blueprints(q, invoice):
    qs = ItemBlueprint.objects.annotate(**_stock_annotations(), base_price=_base_price("pk", invoice))
    if q:
        qs = qs.filter(_blueprint_search_q(q))
    return qs.select_related("category")


def _lines_context(request, invoice):
    bq = (request.GET.get("bq") or "").strip()
    pq = (request.GET.get("pq") or "").strip()
    lotq = (request.GET.get("lotq") or "").strip()
    aq = (request.GET.get("aq") or "").strip()
    kind = request.GET.get("kind") or ""
    lines_url = reverse("inventory:invoice_lines", args=[invoice.pk])
    sale = invoice.is_sale
    tabs = _add_tabs(invoice)

    # Every table has its own param prefix: one context renders them all.
    if sale:
        lot_cols, lot_rows = _plain_columns(columns.invoice_sale_lot()), _sale_lots(lotq)
        pick_cols, pick_rows = _plain_columns(columns.invoice_sale_stock()), _sale_candidates(pq)
    else:
        lot_cols = _plain_columns(columns.invoice_lot(currency()))
        lot_rows = _lot_candidates(lotq).annotate(base_price=_base_price("blueprint_id", invoice))
        pick_cols = _plain_columns(columns.invoice_stock(currency()))
        pick_rows = _line_candidates(invoice, pq).annotate(base_price=_base_price("blueprint_id", invoice))
    lots = _sorted(request, lot_rows, lot_cols, param="lotsort", base=lines_url,
                   target="#lot-region", extra="frag=lots", include="[name=lotq]")
    picks = _sorted(request, pick_rows, pick_cols, param="psort", base=lines_url,
                    target="#pick-region", extra="frag=pick", include="[name=pq]")
    pick_page = _paginate(request, picks, "invoice_pick", param="ppage", size_param="psize")

    # Through the shared helpers: a member's own placement columns are NULL.
    for it in pick_page:
        it.in_assembly = _in_assembly(it)
        it.assigned = _assigned_hop(it)
    bp_cols = _plain_columns(columns.invoice_blueprint(currency()))
    asm_cols = _plain_columns(columns.invoice_assembly())
    bp_page = asm_page = None
    if sale:
        asms = _sorted(request, _sale_assemblies(aq), asm_cols, param="asort", base=lines_url,
                       target="#assembly-region", extra="frag=assemblies", include="[name=aq]")
        asm_page = _paginate(request, asms, "invoice_assembly", param="apage", size_param="asize")
    else:
        bps = _sorted(request, _line_blueprints(bq, invoice), bp_cols, param="bsort", base=lines_url,
                      target="#bp-region", extra="frag=blueprints", include="[name=bq]")
        bp_page = _paginate(request, bps, "invoice_bp", param="bpage", size_param="bsize")
    line_cols = _plain_columns(columns.invoice_line(currency()))
    text = columns.text_key
    _recall(request, "invoice_lines", search="lq", sort="lsort", dates=False)
    lq = (request.GET.get("lq") or "").strip()
    stock_options = _line_stock_options()
    stock_keys = [o["key"] for o in stock_options]
    stock_checked = set(_checked(request, "lstates", stock_keys, stock_keys, "invoice_lines"))
    every = _line_rows(invoice)
    pending = [r["line"] for r in every if r["line"].pending]
    rows = [r for r in every if r["stock"] in stock_checked]
    if lq:
        rows = [r for r in rows if _line_matches(r, lq.lower())]

    # Omitted when nothing is hidden: an empty "lstates=" is a real answer, "hide everything".
    narrowed = stock_checked != set(stock_keys)
    lstates = ",".join(k for k in stock_keys if k in stock_checked) if narrowed else ""
    line_extra_qs = "frag=lines" + ("&lstates=%s" % lstates if narrowed else "")
    rows = _sorted(request, rows, line_cols, param="lsort", python_keys={
        "id": lambda r: r["line"].pk,
        "item_blueprint": lambda r: text(r["line"].label),
        "stock": lambda r: stock_keys.index(r["stock"]),
        "quantity": lambda r: r["line"].qty,
        "unit_price": lambda r: r["line"].unit_price,
        "total": lambda r: r["total"],
    }, base=lines_url, target="#lines-region", extra=line_extra_qs, include="[name=lq]")
    return {
        "obj": invoice,
        "bar": _invoice_lines_bar(invoice),
        "line_page": _paginate(request, rows, "invoice_lines", param="lpage", size_param="lsize"),
        "lq": lq,
        "line_extra_qs": line_extra_qs,
        "line_columns": line_cols["columns"], "line_sort": line_cols["sort"],
        "line_status_options": stock_options,
        "line_status_initial": {k: (k in stock_checked) for k in stock_keys},
        "pending_plan": pending,
        "pending_n": len(pending),
        "items_off": perms.why_not(request.user, [("items",)], perms.Level.EDIT),
        "has_labels": _invoice_label_items(invoice).exists(),
        "line_kind": kind if kind in tabs else tabs[0],
        "pick_off": _sale_off(request.user, invoice, InvoiceLine.Kind.EXISTING),
        "lot_off": _sale_off(request.user, invoice, _LOT_TAB),
        "asm_off": _sale_off(request.user, invoice, _ASSEMBLY_TAB),
        "default_vat_rate": SystemSettings.load().default_vat_rate,
        "has_shipping": any(r["line"].kind == InvoiceLine.Kind.SHIPPING for r in every),
        "has_vat": any(r["line"].kind == InvoiceLine.Kind.VAT for r in every),
        "bq": bq,
        "bp_page": bp_page,
        "bp_columns": bp_cols["columns"], "bp_sort": bp_cols.get("sort"),
        "pq": pq,
        "pick_page": pick_page,
        "pick_columns": pick_cols["columns"], "pick_sort": pick_cols["sort"],
        "lotq": lotq,
        "lot_page": _paginate(request, lots, "invoice_lot", param="lotpage", size_param="lotsize"),
        "lot_columns": lot_cols["columns"], "lot_sort": lot_cols["sort"],
        "aq": aq,
        "asm_page": asm_page,
        "asm_columns": asm_cols["columns"], "asm_sort": asm_cols.get("sort"),
        "lines_url": lines_url,
        "add_url": reverse("inventory:invoice_add_line", args=[invoice.pk]),
        "update_url": reverse("inventory:invoice_update_line", args=[invoice.pk]),
        "remove_url": reverse("inventory:invoice_remove_line", args=[invoice.pk]),
        "create_url": reverse("inventory:invoice_create_items", args=[invoice.pk]),
        "labels_url": reverse("inventory:invoice_labels", args=[invoice.pk]),
        **_warehouse_choice(),
    }


@login_required
def invoice_lines(request, pk):
    obj = get_object_or_404(Invoice, pk=pk)
    ctx = _lines_context(request, obj)
    frag = request.GET.get("frag")
    if request.htmx and frag == "blueprints":
        return render(request, "inventory/_invoice_blueprint_picker.html", ctx)
    if request.htmx and frag == "pick":
        return render(request, "inventory/_invoice_line_picker.html",
                      {**ctx, **_phone_qr("phone_invoice", obj.pk)})
    if request.htmx and frag == "lots":
        return render(request, "inventory/_invoice_lot_picker.html",
                      {**ctx, **_phone_qr("phone_invoice", obj.pk)})
    if request.htmx and frag == "assemblies":
        return render(request, "inventory/_invoice_assembly_picker.html",
                      {**ctx, **_phone_qr("phone_invoice", obj.pk)})
    if request.htmx and frag == "lines":
        return render(request, "inventory/_invoice_lines_table.html", ctx)
    return render(request, "inventory/invoice_lines.html", {
        **ctx, **_entity_page(obj, "lines"), **_phone_qr("phone_invoice", obj.pk),
    })


# ---------------------------------------------------------------------------
# Changing lines
# ---------------------------------------------------------------------------

# The invoice's own supplier when it sells this blueprint, else the preferred one: a price to check, not a quote.
def _invoice_option(bp, invoice):
    options = list(bp.supplier_options.all())
    return next((o for o in options if o.supplier_id == invoice.supplier_id), options[0] if options else None)


# None on a sale: the catalog holds what suppliers charge, never a selling price.
def _catalog_price(bp, amount, invoice):
    option = _invoice_option(bp, invoice) if bp and not invoice.is_sale else None
    return round_price(_tier_price(option, amount)) if option else None


@login_required
@require_POST
def invoice_add_line(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    method = request.POST.get("kind") or _add_tabs(invoice)[0]
    if method not in (*_STOCK_TABS, InvoiceLine.Kind.NONSTOCK, InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT):
        method = _add_tabs(invoice)[0]

    # A stock line's price is read off the catalog, never posted; a sale's is typed on the line afterwards.
    paid = None
    if method in (InvoiceLine.Kind.NONSTOCK, InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT):
        paid = round_price(_decimal_or_none(request.POST.get("unit_price")))
    lot = request.POST.get("lot") or ""
    _add_line(request, invoice, method,
              text=(request.POST.get("text") or "").strip(),
              bp=ItemBlueprint.objects.filter(pk=request.POST.get("blueprint")).first(),
              amount=_decimal_or_none(request.POST.get("qty")),
              picked=[int(v) for v in request.POST.getlist("sel") if v.isdigit()],
              paid=paid, calculated="calculated" in request.POST,
              vat_rate=_decimal_or_none(request.POST.get("vat_rate")),
              lot=int(lot) if lot.isdigit() else None, location=_posted_warehouse(request))

    # A popup posts the tab it was opened over, so the page comes back as it was.
    return redirect(_lines_url(invoice, request.POST.get("tab") or method))


# kind is the add method, so it may be _LOT_TAB or _ASSEMBLY_TAB, which add an EXISTING line.
def _add_line(request, invoice, kind, text="", bp=None, amount=None, picked=(), paid=None,
              calculated=False, vat_rate=None, lot=None, location=None):
    rate = None
    pile = None
    abp = None
    sale = invoice.is_sale
    if kind in _STOCK_TABS and kind not in _add_tabs(invoice):
        fail(request, _off_tab(invoice))
        return
    why = _sale_off(request.user, invoice, kind)
    if why:
        fail(request, why)
        return
    if kind == InvoiceLine.Kind.NONSTOCK:
        if not text:
            fail(request, _("Describe the item"))
            return
        if amount is None or not amount.is_finite() or amount <= 0:
            fail(request, _("Enter a quantity"))
            return
        if paid is None:
            fail(request, _("Enter the unit price"))
            return
    elif kind in (InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT):
        if invoice.lines.filter(kind=kind).exists():
            fail(request, _line_taken(kind))
            return
        if kind == InvoiceLine.Kind.VAT and calculated:
            if vat_rate is None or not (vat_rate.is_finite() and 0 <= vat_rate <= 100):
                fail(request, _("Enter a VAT rate from 0 to 100 %"))
                return
            rate, paid = vat_rate.quantize(Decimal("0.01")), None
        elif paid is None:
            fail(request, _("Enter the price"))
            return
        amount = Decimal("1")
    elif kind == InvoiceLine.Kind.NEW:
        if bp is None:
            fail(request, _("Choose a blueprint"))
            return
        if amount is None or amount <= 0:
            fail(request, _("Enter a quantity"))
            return
        if bp.fractional(amount):
            fail(request, _("Whole numbers only"))
            return
        if location is None:
            fail(request, _("Choose a warehouse location"))
            return
    elif kind == _LOT_TAB:
        piles = _sale_lots("") if sale else _lot_piles()
        pile = piles.select_related("blueprint").filter(pk=lot).first() if lot else None
        if pile is None:
            fail(request, _("Choose a lot"))
            return
        if amount is None or not amount.is_finite() or amount <= 0:
            fail(request, _("Enter a quantity"))
            return
        if pile.blueprint.fractional(amount):
            fail(request, _("Whole numbers only"))
            return
        if sale and amount > pile.stock:
            fail(request, _("Only %(q)s on hand") % {"q": qty(pile.stock)})
            return
        if not sale and amount > pile.room:
            fail(request, _lot_room_left(pile))
            return
        kind, bp = InvoiceLine.Kind.EXISTING, pile.blueprint
    else:
        # The blueprint comes from the ticked stock, never posted beside it, so the two cannot disagree.
        if kind == _ASSEMBLY_TAB:
            pool = _sale_assemblies("")
        else:
            pool = _sale_candidates("") if sale else _line_candidates(invoice, "")
        claimable = {o.pk: o for o in pool.filter(pk__in=picked)}
        chosen = [claimable[i] for i in picked if i in claimable]
        if not chosen:
            fail(request, _("Nothing selected"))
            return
        if len({o.blueprint_id for o in chosen}) > 1:
            fail(request, _("Pick stock of one blueprint"))
            return
        if kind == _ASSEMBLY_TAB:
            kind, abp = InvoiceLine.Kind.EXISTING, chosen[0].blueprint
        else:
            bp = chosen[0].blueprint
        picked = [o.pk for o in chosen]

        # Counted, never typed: what arrived or left is exactly what was ticked.
        amount = Decimal(len(chosen))

    line = _save_line(invoice, kind, bp, amount, text=text, picked=picked,
                      paid=paid, vat_rate=rate, pile=pile, location=location, abp=abp)[0]
    ok(request, _("%(name)s added") % {"name": line.label})


def _merge_target(invoice, kind, bp, pile=None, location=None, abp=None):
    if abp is not None:
        return invoice.lines.filter(assembly_blueprint=abp, kind=kind).order_by("position", "id").first()
    if bp is None:
        return None
    same = invoice.lines.filter(blueprint=bp, kind=kind)
    if kind == InvoiceLine.Kind.NEW:
        same = same.filter(pending=True, location=location)
    elif not bp.is_individual:
        same = same.filter(lot_item=pile)
    return same.order_by("position", "id").first()


def _save_line(invoice, kind, bp, amount, text="", picked=(), paid=None, vat_rate=None, pile=None,
               location=None, abp=None):
    if kind not in (InvoiceLine.Kind.NEW, InvoiceLine.Kind.EXISTING):
        bp = None
    line = _merge_target(invoice, kind, bp, pile, location, abp)
    merged = line is not None
    if merged:
        line.qty = (line.qty or Decimal("0")) + amount

        # A typed price survives a merge; a catalog one is re-read at the new total.
        if paid is not None:
            line.unit_price, line.price_edited = paid, True
        elif not line.price_edited:
            line.unit_price = _catalog_price(bp, line.qty, invoice)
        line.save(update_fields=["qty", "unit_price", "price_edited", "updated_at"])
    else:
        unit_price = paid
        if paid is None and bp is not None:
            unit_price = _catalog_price(bp, amount, invoice)
        last = invoice.lines.aggregate(n=Max("position"))["n"]
        new = kind == InvoiceLine.Kind.NEW
        line = InvoiceLine.objects.create(
            invoice=invoice, kind=kind, blueprint=bp, assembly_blueprint=abp, text=text, qty=amount,
            unit_price=unit_price, price_edited=paid is not None, vat_rate=vat_rate, lot_item=pile, pending=new,
            location=location if new else None, position=(last or 0) + 1)

    if kind == InvoiceLine.Kind.EXISTING and invoice.is_sale:
        _sell(line, picked, pile, amount)
    elif kind == InvoiceLine.Kind.EXISTING:
        Item.objects.filter(pk__in=picked).update(invoice_line=line)
        _log_linked(line, amount, picked, pile)

    if merged:
        log_activity(invoice, Verb.EDITED, "line_topped", qty=plain_qty(amount), what=line.label,
                     total=plain_qty(line.qty))
    else:
        log_activity(invoice, Verb.EDITED, "line_added", what=line.label)
    _refresh_vat(invoice)
    return line, merged


# Every path that adds, edits or removes a line must call this, so the stored VAT is never stale.
def _refresh_vat(invoice):
    lines = list(invoice.lines.all())
    base = sum((ln.line_total or Decimal("0") for ln in lines if ln.kind != InvoiceLine.Kind.VAT),
               Decimal("0"))
    for ln in lines:
        if ln.vat_rate is None:
            continue
        amount = round_price(base * ln.vat_rate / 100)
        if ln.unit_price != amount:
            ln.unit_price = amount
            ln.save(update_fields=["unit_price", "updated_at"])


@login_required
@require_POST
def invoice_update_line(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    _update_line(request, invoice)
    return redirect(_lines_url(invoice, request.POST.get("kind")))


# Only a non-stock or pending line's quantity is editable: a created or linked one is what stock holds.
def _update_line(request, invoice):
    line = invoice.lines.filter(pk=request.POST.get("line")).first()
    if line is None:
        fail(request, _("Not on this invoice"))
        return

    changed = []
    price = round_price(_decimal_or_none(request.POST.get("unit_price")))
    if "unit_price" in request.POST and line.vat_rate is not None:
        fail(request, _("%(name)s is calculated") % {"name": line.label})
        return
    if "unit_price" in request.POST and price is None:
        fail(request, _("Enter the unit price"))
        return
    if "unit_price" in request.POST and price != line.unit_price:
        line.unit_price = price

        # Only on a real change, and never cleared: a user has had an opinion about this price.
        line.price_edited = True
        changed.append(gettext_noop("Unit price"))
    if (line.kind == InvoiceLine.Kind.NONSTOCK or line.pending) and "qty" in request.POST:
        amount = _decimal_or_none(request.POST.get("qty"))
        if amount is None or not amount.is_finite() or amount <= 0:
            fail(request, _("Enter a quantity"))
            return
        if line.pending and line.blueprint.fractional(amount):
            fail(request, _("Whole numbers only"))
            return
        if amount != line.qty:
            line.qty = amount
            changed.append(gettext_noop("Quantity"))

            # As on a merge: a catalog price is re-read at the new amount.
            if line.pending and not line.price_edited and "unit_price" not in request.POST:
                line.unit_price = _catalog_price(line.blueprint, amount, invoice)

    if not changed:
        ok(request, _("Nothing changed"))
        return
    line.save(update_fields=["qty", "unit_price", "price_edited", "updated_at"])
    _refresh_vat(invoice)
    log_activity(invoice, Verb.EDITED, "line_changed", fields=changed, what=line.label)
    ok(request, _("%(name)s saved") % {"name": line.label})


@login_required
@require_POST
def invoice_remove_line(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    _remove_lines(request, invoice, [int(v) for v in request.POST.getlist("sel") if v.isdigit()])
    return redirect(_lines_url(invoice, request.POST.get("kind")))


# Unlinks only: the stock a line created or linked stays, as it does when its invoice is deleted.
def _remove_lines(request, invoice, ids):
    lines = list(invoice.lines.filter(pk__in=ids).select_related("blueprint"))
    if not lines:
        fail(request, _("Nothing selected"))
        return

    # One batch per click, as deleting invoices is.
    batch = _delete_batch()
    for line in lines:
        label = line.label
        _unlink_invoice_line(line)
        line.delete(batch=batch)
        log_activity(invoice, Verb.EDITED, "line_removed", what=label)
    _refresh_vat(invoice)
    n = len(lines)
    ok(request, _("%(name)s removed") % {"name": label} if n == 1
       else ngettext("%(n)d item removed", "%(n)d items removed", n) % {"n": n})


# htmx only: a plain post would land on a bare fragment.
@login_required
@require_POST
def invoice_create_items(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    lines = list(invoice.lines.filter(pending=True).select_related("blueprint", "location"))
    made = []
    for line in lines:
        made += _create_stock(line)
    if not lines:
        fail(request, _("Nothing to create"))
    elif len(lines) == 1:
        ok(request, _("%(name)s created") % {"name": lines[0].label})
    else:
        ok(request, ngettext("%(n)d item created", "%(n)d items created", len(lines)) % {"n": len(lines)})
    tokens = ["item:%d" % item.pk for item in made]
    return render(request, "inventory/_invoice_created.html", {
        **_lines_context(request, invoice), **_phone_qr("phone_invoice", invoice.pk),
        **(_label_modal_context(request, tokens) if tokens else {}),
    })


def _lines_url(invoice, tab=None):
    url = reverse("inventory:invoice_lines", args=[invoice.pk])
    tabs = _add_tabs(invoice)
    if tab in tabs and tab != tabs[0]:
        url += "?kind=%s" % tab
    return url


def _decimal_or_none(raw):
    raw = (raw or "").strip().replace(",", ".")
    if not raw:
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


# ---------------------------------------------------------------------------
# Invoice downloads
# ---------------------------------------------------------------------------

def _invoice_docs(ids):
    rows = list(Attachment.objects.filter(entity_type="invoice", entity_id__in=ids))
    rows += list(GalleryImage.objects.filter(entity_type="invoice", entity_id__in=ids))
    rows.sort(key=lambda r: (r.entity_id, r.pk))
    return rows


@login_required
def invoice_download(request, pk):
    obj = get_object_or_404(Invoice, pk=pk)
    rows = _invoice_docs([obj.pk])
    if not rows:
        fail(request, _("No file attached"))
        return redirect("inventory:invoice_list")
    if len(rows) == 1:
        return media.serve_file(rows[0].file.name, rows[0].original_name, attachment=True)
    resp = StreamingHttpResponse(_zip_chunks(rows), content_type="application/zip")
    stem = slugify(obj.display_name) or "invoice"
    resp["Content-Disposition"] = f'attachment; filename="{stem}-files.zip"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


@login_required
def invoice_bulk_zip(request):
    ids = {int(sid) for kind, _sep, sid in (t.partition(":") for t in request.GET.getlist("sel"))
           if kind == "invoice" and sid.isdigit()}
    invoices = list(Invoice.objects.filter(pk__in=ids).order_by("id"))
    rows = _invoice_docs([i.pk for i in invoices])
    if not rows:
        fail(request, _("No files attached"))
        return redirect("inventory:invoice_list")
    folders, seen = {}, {}
    for inv in invoices:
        base = slugify(inv.display_name) or "invoice"
        nth = seen.get(base, 0) + 1
        seen[base] = nth
        folders[inv.pk] = f"{base}/" if nth == 1 else f"{base}-{inv.pk}/"
    resp = StreamingHttpResponse(
        _zip_chunks(rows, folder_for=lambda row: folders.get(row.entity_id, "")),
        content_type="application/zip")
    resp["Content-Disposition"] = 'attachment; filename="invoices.zip"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp


# ---------------------------------------------------------------------------
# Order list
# ---------------------------------------------------------------------------

# Open builds take the stock above min. stock before an availability alarm does.
_ORDER_REASONS = ("open_build", "min_build")

# A halted build is paused on purpose, and a completed one takes nothing more.
_OPEN_BUILDS = ("not_started", "in_progress")


def _order_options(section="items"):
    kind, why = _("Type"), _("Source")
    return [
        {"key": "individual", "label": _("Individual item"), "icon": "item", "group": kind},
        {"key": "lot", "label": _("Lot item"), "icon": "lot", "group": kind},
        {"key": "for_stock", "label": _("Min. stock"), "group": why, "plain": True, "off": section != "items"},
        {"key": "for_assembly", "label": _("Assemblies"), "group": why, "plain": True, "off": section == "items"},
    ]


def _order_labels(section):
    own = _("Min. stock only") if section == "items" else _("Assemblies only")
    return own, _("Min. stock & Assemblies")


def _order_bar(build_stock):
    needs = _order_needs(build_stock)
    stock, assembly = _order_options("items"), _order_options("assembly")
    stock_only, both = _order_labels("items")
    return [
        _fact(stock_only, len(_order_rows(needs, set(_defaults(stock))))),
        {**_fact(_order_labels("assembly")[0], len(_order_rows(needs, set(_defaults(assembly))))),
         "route": "inventory:assembly_order_list", "query": {}},  # empty: that tab's own default
        _fact(both, len(_order_rows(needs, {o["key"] for o in stock})),
              options=stock, keys=("for_stock", "for_assembly")),
    ]


# Every need counts for every user, so two people never see different amounts for the same part.
def _order_demands(build_stock):
    found = defaultdict(list)
    for pk, least in ItemBlueprint.objects.filter(min_stock__gt=0).values_list("pk", "min_stock"):
        found[pk].append({"reason": "min_stock", "need": "for_stock", "qty": least})
    low = [bp for bp, can in build_stock.values() if _build_stock_key(bp, can) in ("below_min", "out_of_stock")]
    for bp in low:
        for pk, need in _flatten_blueprint(bp, Decimal(bp.min_buildable)).items():
            found[pk].append({"reason": "min_build", "need": "for_assembly", "qty": need})
    builds = _assembly_states(Assembly.objects.all())
    ids = [pk for pk, b in builds.items() if b.key in _OPEN_BUILDS]
    have = _assembly_have(ids)
    for a in Assembly.objects.filter(pk__in=ids).select_related("blueprint").prefetch_related("blueprint__materials"):
        for m in a.blueprint.materials.all():
            short = m.qty - have.get((a.pk, m.item_blueprint_id), Decimal("0"))
            if short > 0:
                found[m.item_blueprint_id].append({"reason": "open_build", "need": "for_assembly", "qty": short})
    return found


# Bought but not yet in stock: the pending lines Create pending items will turn into stock.
def _on_order(blueprints):
    found = dict(InvoiceLine.objects.filter(blueprint__in=blueprints, pending=True).order_by()
                 .values("blueprint_id").annotate(s=Sum("qty")).values_list("blueprint_id", "s"))
    return {bp.pk: found.get(bp.pk) or Decimal("0") for bp in blueprints}


# Every blueprint any need names, of both kinds: one page reads it for several sets of ticked states.
def _order_needs(build_stock):
    demands = _order_demands(build_stock)
    blueprints = list(ItemBlueprint.objects.filter(pk__in=list(demands)).prefetch_related(
        "supplier_options__supplier", "supplier_options__price_tiers"))
    return {"demands": demands, "blueprints": blueprints,
            "free": _free_stock(blueprints), "ordered": _on_order(blueprints)}


# Min. stock is a reserve no build takes; what is on order counts as stock, or it would be ordered twice.
def _order_rows(needs, checked):
    demands, free, ordered = needs["demands"], needs["free"], needs["ordered"]
    blueprints = [bp for bp in needs["blueprints"] if ("individual" if bp.is_individual else "lot") in checked]
    words = {o["key"]: o["label"] for o in _order_options()}
    out = []
    for bp in blueprints:
        have = free[bp.pk] + ordered[bp.pk]
        reserve = sum((d["qty"] for d in demands[bp.pk] if d["need"] == "for_stock"), Decimal("0"))
        left = max(have - reserve, Decimal("0"))
        split = {"for_stock": max(reserve - have, Decimal("0")), "for_assembly": Decimal("0")}
        for d in sorted((d for d in demands[bp.pk] if d["need"] == "for_assembly"),
                        key=lambda d: _ORDER_REASONS.index(d["reason"])):
            short = max(d["qty"] - left, Decimal("0"))
            left -= d["qty"] - short
            split["for_assembly"] += short
        parts = [k for k in ("for_stock", "for_assembly") if k in checked and split[k] > 0]
        if not parts:
            continue
        sel = bp.preferred_supplier
        to_order = sum(split[k] for k in parts)
        unit_price = _tier_price(sel, to_order) if sel else None
        both = len(parts) > 1
        out.append({
            "blueprint": bp, "selected": sel, "stock": free[bp.pk], "on_order": ordered[bp.pk],
            "to_order": to_order,
            "unit": "" if bp.is_individual else bp.unit,
            "supplier": sel.supplier.name if sel else "",
            "code": sel.supplier_code if sel else "",
            "lead": sel.lead_time_days if sel else None,
            "unit_price": unit_price,
            "total": unit_price * to_order if unit_price is not None else None,
            "source": " & ".join(words[k] + (" (%s)" % qty(split[k]) if both else "") for k in parts),
        })
    return out


def _order_match(row, q):
    digits = q.lstrip("#")
    if digits.isdigit() and int(digits) == row["blueprint"].pk:
        return True
    q = q.lower()
    return any(q in (t or "").lower() for t in (row["blueprint"].name, row["supplier"], row["code"]))


# The rows the page shows, so its downloads hold what the table does. A download carries its states, so never remembers.
def _order_shown(request, options, table=None):
    if table:
        _recall(request, table, dates=False)
    q = (request.GET.get("q") or "").strip()
    keys = [o["key"] for o in options]
    checked = set(_checked(request, "states", keys, _defaults(options), table))
    needs = _order_needs(_build_stock())
    rows = _order_rows(needs, checked)
    if q:
        rows = [r for r in rows if _order_match(r, q)]
    return rows, checked, needs


@login_required
def order_list(request, section="items"):
    options = _order_options(section)
    rows, checked, needs = _order_shown(
        request, options, "order_list" if section == "items" else "assembly_order_list")
    q = (request.GET.get("q") or "").strip()
    keys = [o["key"] for o in options]
    only, both = _order_labels(section)
    every = [r for r in _order_rows(needs, set(keys)) if not q or _order_match(r, q)]
    facts = [_fact(only, None),
             _fact(both, len(every), options=options, keys=("for_stock", "for_assembly"))]
    rows.sort(key=lambda r: columns.text_key(r["blueprint"].name))
    cols = _column_context(request, columns.order_list(SystemSettings.load().currency_symbol),
                           table="order_list")
    text = columns.text_key
    rows = _sorted(request, rows, cols, default="supplier", python_keys={
        "id": lambda r: r["blueprint"].pk,
        "name": lambda r: text(r["blueprint"].name),
        "unit": lambda r: text(r["unit"]),
        "supplier": lambda r: text(r["supplier"]),
        "code": lambda r: text(r["code"]),
        "stock": lambda r: r["stock"],
        "on_order": lambda r: r["on_order"],
        "to_order": lambda r: r["to_order"],
        "unit_price": lambda r: r["unit_price"],
        "total": lambda r: r["total"],
        "lead": lambda r: r["lead"],
        "source": lambda r: text(r["source"]),
    })
    page = _paginate(request, rows, "order_list")
    cost = sum((r["total"] for r in rows if r["total"] is not None), Decimal("0"))
    query = urlencode({"q": q, "states": ",".join(k for k in keys if k in checked)})
    ctx = {
        "page_obj": page, "q": q,
        "bar": _info_bar(request, facts + [_fact(_("Total price"), price(cost))],
                         len(_order_rows(needs, set(_defaults(options)))), len(rows), options),
        "status_options": options,
        "status_initial": {k: (k in checked) for k in keys},
        "suppliers_csv_url": "%s?%s" % (reverse("inventory:order_list_suppliers_csv"), query),
        "orders_zip_url": "%s?%s" % (reverse("inventory:order_list_orders_zip"), query),
        "suppliers_restricted": not request.user.can_view("partners"),
        **cols, **_section(section), **_list_tabs(request, section, "order"),
        **(_ITEMS_NAV if section == "items" else {}),
    }
    return render(request, "inventory/_order_table.html" if request.htmx
                  else "inventory/order_list.html", ctx)


@login_required
def order_list_suppliers_csv(request):
    return _suppliers_csv(request, _order_shown(request, _order_options())[0], "order-list")


@login_required
def order_list_orders_zip(request):
    rows = _order_shown(request, _order_options())[0]
    if not rows:
        fail(request, _("Nothing to download"))
        return redirect(referer(request) or "%s?%s" % (reverse("inventory:order_list"), request.GET.urlencode()))
    return _orders_zip([(r["blueprint"], r["selected"], r["to_order"]) for r in rows], "order-list")


# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------

# Keyed by the route's model, which is also the form's target_mode.
_MAINTENANCE_TARGETS = {"assembly": (Assembly, "serviced_assembly"),
                        "item": (Item, "serviced_item")}


def _maintenance_state_labels():
    return dict(Maintenance.Status.choices)


# JSONB containment finds an open task only because done is always stored as a boolean.
def _maintenance_status_options():
    status, checklist = _("Status"), _("Checklist")
    open_task = Q(checklist__contains=[{"done": False}])
    empty = Q(checklist=[])
    return [{"key": k, "label": label, "group": status, "q": Q(status=k)}
            for k, label in _maintenance_state_labels().items()] + [
        {"key": "all_done", "label": _("All done"), "group": checklist, "q": ~empty & ~open_task},
        {"key": "open_tasks", "label": _("Open tasks"), "group": checklist, "q": open_task},
        {"key": "no_checklist", "label": _("No checklist"), "group": checklist, "q": empty},
    ]


# The Checklist pill's class: the key of the box above that holds the record.
def _checklist_key(done, total):
    if not total:
        return "no_checklist"
    return "all_done" if done == total else "open_tasks"


_READY_TO_CLOSE = ("in_progress", "all_done")
_CLOSED_OPEN_TASKS = ("done", "open_tasks")


def _maintenance_base_qs():
    return (
        Maintenance.objects.select_related("serviced_assembly", "serviced_item",
                                           "serviced_item__blueprint", "maintainer_partner",
                                           "created_by", "updated_by")

        # By email, the same order sort_maintainer uses, so a row prints the user it sorts by.
        .prefetch_related(Prefetch("maintainer_users",
                                   queryset=get_user_model().objects.order_by("email")))
        .annotate(
            sort_target=Coalesce("serviced_assembly__name", "serviced_item__name",
                                 output_field=TextField()),
            sort_maintainer=Case(
                When(maintainer=Maintenance.Maintainer.PARTNER,
                     then=F("maintainer_partner__name")),
                When(maintainer=Maintenance.Maintainer.OTHER,
                     then=NullIf("maintainer_other", Value(""), output_field=TextField())),
                default=Subquery(get_user_model().objects.filter(maintenance=OuterRef("pk"))
                                 .order_by("email").values("email")[:1]),
                output_field=TextField()),
            sort_status=Case(
                *[When(status=key, then=Value(rank))
                  for rank, key in enumerate(Maintenance.Status.values)],
                default=Value(len(Maintenance.Status.values)),
                output_field=IntegerField()),
        )
    )


# Needs _maintenance_base_qs (sort_target). Users through Exists: a join repeats a record per user.
def _maintenance_search_q(q):
    cond = _text_search_q(q, [
        "name", "note", "search_text", "maintainer_other", "maintainer_partner__name", "checklist",
        "sort_target", "serviced_assembly__blueprint__name",
    ])
    users = Q()
    for field in ("email", "first_name", "last_name"):
        users |= Q(**{field + "__icontains": q})
    cond |= Exists(get_user_model().objects.filter(maintenance=OuterRef("pk")).filter(users))

    # A blank name prints as "Maintenance #id", so the word itself finds those.
    ql = q.lower()
    if len(ql) >= 3 and (ql in "maintenance" or "maintenance" in ql):
        cond |= Q(name="")
    return cond


def _maintenance_progress_key(m):
    done, total = m.progress
    return done / total if total else None


def _maintenance_bar(rows):
    counted = [((k,), label) for k, label in _maintenance_state_labels().items()] + [
        (_READY_TO_CLOSE, _("Ready to close")), (_CLOSED_OPEN_TASKS, _("Completed with open tasks"))]
    return _keyed_bar(rows, _("Maintenance"), _maintenance_status_options(), counted)


def _maintenance_table(request, qs, table, target=True):
    whole = qs
    _recall(request, table)
    q = (request.GET.get("q") or "").strip()
    if q:
        qs = qs.filter(_maintenance_search_q(q))
    schema = FieldSchema.fields_for(Maintenance)
    labels = _maintenance_state_labels()
    options = _maintenance_status_options()
    status_keys = [o["key"] for o in options]
    cf_groups = custom_fields.filter_options(
        schema, custom_fields.used_values(Maintenance.objects.values_list("field_values", flat=True),
                                          custom_fields.value_keys(schema)))
    keys = status_keys + [k for g in cf_groups
                          for k in [g["on_key"]] + [o["key"] for o in g["options"]]]
    checked = set(_checked(request, "states", keys, _defaults(options), table, _cf_stable(cf_groups)))
    filtering = checked != set(_defaults(options))
    cf_cond = _cf_filter_condition(cf_groups, checked)
    if cf_cond is not None:
        qs = qs.filter(cf_cond)
    filters = _row_filters(request, dates=[("completed_on", _("Completed on")),
                                           ("created_at", _("Created on")),
                                           ("updated_at", _("Edited on"))])
    if filters["condition"] is not None:
        qs = qs.filter(filters["condition"])
    counted = qs
    narrow = _narrowing(options, checked)
    if narrow is not None:
        qs = qs.filter(narrow)
    cols = _column_context(request, columns.maintenance(target),
                           custom_fields.column_options(schema), table=table)
    qs = _sorted(request, qs, cols, python_keys={"checklist": _maintenance_progress_key})
    page_obj = _paginate(request, qs, table)
    back = "" if target else "?" + urlencode({"next": request.path})
    for m in page_obj:
        m.state_label = labels.get(m.status, m.status)
        m.done, m.total = m.progress
        m.checklist_state = _checklist_key(m.done, m.total)
        m.delete_url = reverse("inventory:maintenance_delete", args=[m.pk]) + back
    _attach_cf_cells(page_obj, cols["extra_columns"], lambda _o: schema)
    return {
        "page_obj": page_obj,
        "bar": _info_bar(request, _maintenance_bar(counted), whole.count(), page_obj.paginator.count,
                         options) if target else None,
        "q": q,
        "status_options": options,
        "cf_filters": cf_groups,
        "status_initial": {k: (k in checked) for k in keys},
        "states": ",".join(k for k in keys if k in checked) if filtering else "",
        "dates": filters["dates"],
        **cols,
    }


@login_required
def maintenance_list(request):
    ctx = _maintenance_table(request, _maintenance_base_qs(), "maintenance")
    return render(request,
                  "inventory/_maintenance_table.html" if request.htmx
                  else "inventory/maintenance_list.html",
                  {**ctx, **_section("maintenance"),
                   **_import_button(request, "maintenance")})


@login_required
def target_maintenance(request, model, pk):
    unit_model, field = _MAINTENANCE_TARGETS[model]
    obj = get_object_or_404(unit_model, pk=pk)
    if model == "item" and not obj.is_individual:
        raise Http404("a lot item is not serviced")
    ctx = _maintenance_table(request, _maintenance_base_qs().filter(**{field: obj}),
                             "entity_maintenance", target=False)
    ctx["can"] = perms.area_can(request.user, "maintenance")
    ctx["new_url"] = "%s?%s" % (reverse("inventory:maintenance_create"),
                                urlencode({field: obj.pk}))
    if request.htmx:
        return render(request, "inventory/_maintenance_table.html", ctx)
    page = _entity_page(obj, "maintenance")
    return render(request, "inventory/maintenance_target.html", {
        **ctx, "obj": obj, **page, **(page["head"]["nav"] or {}),
    })


@login_required
def maintenance_preview(request, pk):
    return _overview(request, "maintenance", pk)


def _maintenance_form_ctx(request, form, **extra):
    return {"form": form, "all_users": form.fields["maintainer_users"].queryset, **extra}


def _maintenance_unit(m):
    return m.target


# The action is what happened to the record; moving it to another unit is an edit, as its own row logs it.
_UNIT_VERB = {"unit_created": Verb.CREATED, "unit_deleted": Verb.DELETED, "unit_restored": Verb.RESTORED}


def _log_on_unit(m, message, unit=None, **params):
    unit = unit if unit is not None else _maintenance_unit(m)
    if unit is not None:
        log_activity(unit, _UNIT_VERB.get(message, Verb.EDITED), message, target=m, name=m.display_name,
                     **params)


# before must be read BEFORE validation: is_valid() writes the new FKs onto the instance.
def _log_unit_edit(m, before, edited):
    after = _maintenance_unit(m)
    if before is not None and before != after:
        _log_on_unit(m, "unit_moved_away", unit=before, place=entity_label(after), refs={"place": _ref(after)})
        _log_on_unit(m, "unit_moved_here", unit=after, place=entity_label(before), refs={"place": _ref(before)})
    if edited:
        _log_on_unit(m, "unit_edited")


@login_required
def maintenance_create(request):
    src = Maintenance.objects.filter(pk=request.GET.get("copy")).first() if (
        request.GET.get("copy") or "").isdigit() else None
    initial = _duplicate_initial(request, Maintenance, [
        "serviced_assembly", "serviced_item", "maintainer", "maintainer_partner",
        "maintainer_other", "note"])
    if src is not None and request.method != "POST":
        initial["maintainer_users"] = list(src.maintainer_users.values_list("pk", flat=True))
        initial["target_mode"] = "item" if src.serviced_item_id else "assembly"
    elif src is None:
        for mode, (_unit_model, field) in _MAINTENANCE_TARGETS.items():
            raw = request.GET.get(field) or ""
            if raw.isdigit():
                initial[field], initial["target_mode"] = int(raw), mode
    form = MaintenanceForm(request.POST or None, request.FILES or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        if src is not None:
            obj.checklist = [{"text": r.get("text", ""), "done": False} for r in src.checklist or []]
        obj.save()
        form.save_m2m()
        log_activity(obj, Verb.CREATED, "created")
        _log_on_unit(obj, "unit_created")
        ok(request, _("%(name)s created") % {"name": obj.display_name})
        return _hx_redirect(request, "inventory:maintenance_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/maintenance_form.html", _maintenance_form_ctx(
        request, form, instance=None, title=_("New maintenance"),
        **_section("maintenance")))


@login_required
def maintenance_edit(request, pk):
    obj = get_object_or_404(Maintenance, pk=pk)
    before = _maintenance_unit(obj)
    form = MaintenanceForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        _log_unit_edit(obj, before, _changed_params(
            form, skip=("serviced_assembly", "serviced_item")) is not None)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/maintenance_form.html", _maintenance_form_ctx(
        request, form, instance=obj, **_entity_page(obj, "edit"),
        next=_next_url(request)))


@login_required
@require_POST
def maintenance_delete(request, pk):
    obj = get_object_or_404(Maintenance, pk=pk)
    name = obj.display_name
    log_activity(obj, Verb.DELETED, "deleted")
    _log_on_unit(obj, "unit_deleted")
    obj.delete()
    ok(request, _("%(name)s deleted") % {"name": name})
    return _hx_redirect(request, _next_url(request) or "inventory:maintenance_list")


@login_required
@require_POST
def maintenance_bulk_delete(request):
    rows = list(Maintenance.objects.select_related("serviced_assembly", "serviced_item").filter(
        pk__in=_bulk_ids(request.POST.getlist("sel"), "maintenance")))
    batch = _delete_batch()
    for obj in rows:
        log_activity(obj, Verb.DELETED, "deleted")
        _log_on_unit(obj, "unit_deleted")
        obj.delete(batch=batch)
    if not rows:
        fail(request, _("Nothing selected"))
    else:
        ok(request, _("%(name)s deleted") % {"name": rows[0].display_name} if len(rows) == 1
           else ngettext("%(n)d record deleted", "%(n)d records deleted", len(rows)) % {"n": len(rows)})
    return redirect(referer(request) or "inventory:maintenance_list")


# Must match MaintenanceForm's labels: both land in one feed.
def _maintenance_field_labels():
    return {"serviced_assembly": _("Assembly"), "serviced_item": _("Item"), "status": _("Status"),
            "completed_on": _("Completed on"), "maintainer": _("Maintainer"),
            "maintainer_users": _("Users"), "maintainer_partner": _("Partner"),
            "maintainer_other": _("Other maintainer"), "note": _("Note")}


@login_required
@perms.require("maintenance", perms.Level.EDIT)
def maintenance_bulk_edit_form(request):
    rows = list(Maintenance.objects.filter(
        pk__in=_bulk_ids(request.GET.getlist("sel"), "maintenance")).order_by("-id"))
    if not rows:
        return HttpResponse("")
    return render(request, "inventory/_maintenance_bulk_edit_modal.html", {
        "action": reverse("inventory:maintenance_bulk_edit"),
        "tokens": [f"maintenance:{m.pk}" for m in rows],
        "sub": ngettext("This edit affects %(n)d maintenance record.",
                        "This edit affects %(n)d maintenance records.", len(rows)) % {"n": len(rows)},
        "single": len(rows) == 1,
        **_bulk_images(rows),
        "assemblies": choices.ordered(Assembly.objects.select_related("blueprint")),
        "items": choices.ordered(MaintenanceForm.serviceable_items()),
        "statuses": Maintenance.Status.choices,
        "partners": choices.ordered(Partner.objects.all()),
        "all_users": choices.ordered(get_user_model().objects.all()),
        "cf_fields": FieldSchema.fields_for(Maintenance),
    })


# Mirrors MaintenanceForm.clean(): the Completed date follows the status, the maintainer kind its fields.
@login_required
@perms.require("maintenance", perms.Level.EDIT)
@require_POST
def maintenance_bulk_edit(request):
    rows = list(Maintenance.objects.select_related("serviced_assembly", "serviced_item")
                .prefetch_related("maintainer_users")
                .filter(pk__in=_bulk_ids(request.POST.getlist("sel"), "maintenance")))
    if not rows:
        fail(request, _("Nothing selected"))
        return _back(request)
    cf_fields = FieldSchema.fields_for(Maintenance)
    picked = _bulk_picked(request, ["image", "target", "status", "completed_on", "maintainer", "note"]
                          + (["name"] if len(rows) == 1 else []), cf_fields)
    if not picked:
        fail(request, _("No field ticked"))
        return _back(request)
    name = None
    if "name" in picked:
        name, why = _bulk_name(request, rows[0])
        if why:
            _bulk_refuse(request, why)
            return _back(request)
    unit_assembly = unit_item = None
    if "target" in picked:
        if request.POST.get("target_mode") == "item":
            iid = request.POST.get("serviced_item") or ""
            unit_item = (MaintenanceForm.serviceable_items().filter(pk=iid).first()
                         if iid.isdigit() else None)
            if unit_item is None:
                _bulk_refuse(request, _("Choose an item."))
                return _back(request)
        else:
            aid = request.POST.get("serviced_assembly") or ""
            unit_assembly = Assembly.objects.filter(pk=aid).first() if aid.isdigit() else None
            if unit_assembly is None:
                _bulk_refuse(request, _("Choose an assembly."))
                return _back(request)
    done = Maintenance.Status.DONE
    status = request.POST.get("status") or ""
    if "status" in picked and status not in Maintenance.Status.values:
        _bulk_refuse(request, _("Choose a status."))
        return _back(request)
    completed_on = None
    if "completed_on" in picked:
        try:
            completed_on = datetime.date.fromisoformat((request.POST.get("completed_on") or "").strip())
        except ValueError:
            _bulk_refuse(request, _("Type a date."))
            return _back(request)
        if not all((status if "status" in picked else m.status) == done for m in rows):
            _bulk_refuse(request, _("Some of the ticked records are not completed, so a completion "
                                    "date cannot be set on them."))
            return _back(request)
    mode, partner, other, users = None, None, "", []
    if "maintainer" in picked:
        mode = request.POST.get("maintainer") or ""
        if mode not in Maintenance.Maintainer.values:
            _bulk_refuse(request)
            return _back(request)
        if mode == Maintenance.Maintainer.PARTNER:
            pid = request.POST.get("maintainer_partner") or ""
            partner = Partner.objects.filter(pk=pid).first() if pid.isdigit() else None
            if partner is None:
                _bulk_refuse(request, _("Choose a partner."))
                return _back(request)
        elif mode == Maintenance.Maintainer.OTHER:
            other = (request.POST.get("maintainer_other") or "").strip()[:200]
            if not other:
                _bulk_refuse(request, _("Type who did the work."))
                return _back(request)
        else:
            ids = [int(v) for v in request.POST.getlist("maintainer_users") if v.isdigit()]
            users = sorted(get_user_model().objects.filter(pk__in=ids).values_list("pk", flat=True))
            if not users:
                _bulk_refuse(request, _("Add at least one user."))
                return _back(request)
    cf_error = _bulk_cf_values(request, cf_fields, picked, rows)
    if cf_error:
        _bulk_refuse(request, cf_error)
        return _back(request)
    note = request.POST.get("note") or ""
    image = None
    if "image" in picked:
        image, why = _bulk_image(request, rows)
        if why:
            _bulk_refuse(request, why)
            return _back(request)

    labels = source(_maintenance_field_labels)
    today = timezone.localdate()
    changed = 0
    for m in rows:
        moved, new_users = [], None
        before = _maintenance_unit(m)
        if "name" in picked and _bulk_name_moves(m, name):
            m.name = name
            moved.append(gettext_noop("Name"))
        if image is not None and (m.image.name or "") != image:
            m.image = image or None
            moved.append(gettext_noop("Thumbnail"))
        if "target" in picked:
            if m.serviced_assembly_id != (unit_assembly.pk if unit_assembly else None):
                m.serviced_assembly = unit_assembly
                moved.append(labels["serviced_assembly"])
            if m.serviced_item_id != (unit_item.pk if unit_item else None):
                m.serviced_item = unit_item
                moved.append(labels["serviced_item"])
        if "status" in picked and m.status != status:
            m.status = status
            moved.append(labels["status"])
        date = completed_on if "completed_on" in picked else m.completed_on
        date = (date or today) if m.status == done else None
        if date != m.completed_on:
            m.completed_on = date
            moved.append(labels["completed_on"])
        if mode is not None:
            if m.maintainer != mode:
                m.maintainer = mode
                moved.append(labels["maintainer"])
            if m.maintainer_partner_id != (partner.pk if partner else None):
                m.maintainer_partner = partner
                moved.append(labels["maintainer_partner"])
            if m.maintainer_other != other:
                m.maintainer_other = other
                moved.append(labels["maintainer_other"])
            if sorted(u.pk for u in m.maintainer_users.all()) != users:
                new_users = users
                moved.append(labels["maintainer_users"])
        if "note" in picked and _field_value_differs(m.note, note):
            m.note = note
            moved.append(labels["note"])
        moved += _bulk_cf_apply(m, cf_fields, picked)
        if not moved:
            continue
        m.save()
        if new_users is not None:
            m.maintainer_users.set(new_users)
        log_activity(m, Verb.EDITED, "edited", **_bulk_params(moved, []))
        _log_unit_edit(m, before, any(
            f not in (labels["serviced_assembly"], labels["serviced_item"]) for f in moved))
        changed += 1
    _bulk_report(request, changed)
    return _back(request)


def _parse_checklist(raw):
    try:
        data = json.loads(raw or "[]")
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, list):
        return None
    rows = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("text") or "").strip()[:300]
        if text:
            rows.append({"text": text, "done": bool(entry.get("done"))})
    return rows


@login_required
def maintenance_checklist(request, pk):
    obj = get_object_or_404(Maintenance, pk=pk)
    rows = obj.checklist or []
    started_dirty = False
    if request.method == "POST":
        parsed = _parse_checklist(request.POST.get("checklist_json"))
        if parsed is None:
            fail(request, _("Invalid checklist"))
            started_dirty = True
        else:
            changed = parsed != rows
            if changed:
                obj.checklist = parsed
                obj.save()
                _log_on_unit(obj, "unit_edited")
            _report_builder_edit(
                request, obj, [gettext_noop("Checklist")] if changed else [], _("Checklist saved"))
            return _hx_redirect(request, _next_url(request) or request.path)
    return render(request, "inventory/maintenance_checklist.html", {
        "obj": obj, "checklist_data": rows, "started_dirty": started_dirty,
        **_entity_page(obj, "checklist"),
    })


# ---------------------------------------------------------------------------
# Restore deleted
# ---------------------------------------------------------------------------

# Only entities with pages of their own: restoring a part row alone means nothing.
_TRASH_TYPES = ("item", "itemblueprint", "assembly", "assemblyblueprint", "invoice",
                "maintenance", "category", "partner", "location", "customer")

_trash_model = entity_model

# Parents before children, so one restore can bring back a row and what it belongs to.
_RESTORE_ORDER = ("category", "partner", "location", "customer", "itemblueprint",
                  "assemblyblueprint", "assembly", "item", "invoice", "maintenance")

# Restoring a child while its parent is in the trash would put a live row behind a dead one.
_TRASH_PARENTS = {
    "item": ("blueprint", "assembly"),
    "assembly": ("blueprint",),
    "invoice": ("supplier", "customer"),
    "maintenance": ("serviced_assembly", "serviced_item", "maintainer_partner"),
}

# The in-use checks count live rows only, so these may be deleted by the time their row comes back.
_RESTORE_CLEARS = {
    "item": ("customer",),
    "assembly": ("manufacturer", "customer"),
    "itemblueprint": ("category", "manufacturer"),
}


# One per request, passed to every row it deletes; NULL means a row was deleted on its own.
def _delete_batch():
    return uuid.uuid4()


# Both refusals would otherwise fail at the database: uniqueness is scoped to live rows.
def _restore_block(obj):
    value = (getattr(obj, obj.NAME_FIELD, "") or "").strip()
    if value and name_owner(type(obj), value) is not None:
        return _('"%(name)s" is taken') % {"name": value}
    for field in _TRASH_PARENTS.get(obj._meta.model_name, ()):
        if getattr(obj, f"{field}_id", None) is None:
            continue
        parent = getattr(obj, field)
        if parent is not None and parent.deleted_at is not None:
            return _("Restore %(name)s first") % {"name": entity_label(parent)}
    return None


# Returns (moved, place left). A place emptied by a hard delete, or itself in the trash, gives way to the default.
def _restore_home(obj):
    if not isinstance(obj, (Item, Assembly)) or getattr(obj, "assembly_id", None):
        return False, None
    loc = obj.assigned_location
    if obj.assigned_user_id or (loc is not None and loc.deleted_at is None):
        return False, None
    obj.assigned_location, obj.assigned_user = SystemSettings.load().default_item_location, None
    return True, loc


# Emptied, never blocking: a new row may have taken the deleted one's name, so restoring it could be refused.
def _restore_logged(obj):
    dropped = []
    for field in _RESTORE_CLEARS.get(obj._meta.model_name, ()):
        if getattr(obj, f"{field}_id", None) is not None and getattr(obj, field).deleted_at is not None:
            setattr(obj, field, None)
            label = source(str, obj._meta.get_field(field).verbose_name)
            dropped.append(label[0].upper() + label[1:])
    obj.restore()
    log_activity(obj, Verb.RESTORED, "restored")
    if dropped:
        log_activity(obj, Verb.EDITED, "edited", **_bulk_params(dropped, []))


def _trash_rows():
    rows = []
    kinds = _entity_kinds()
    for etype in _TRASH_TYPES:
        model = _trash_model(etype)
        qs = model.all_objects.filter(deleted_at__isnull=False).select_related("deleted_by", "created_by")
        kind = _kind(kinds, etype)
        for obj in qs:
            rows.append({
                "etype": etype, "obj": obj, "token": f"{etype}:{obj.pk}",
                "label": entity_label(obj), "id_note": _id_note(obj), "kind": kind,
                "icon": "icons/lucide/%s.html" % kind["icon"], "icon_tip": kind["one"],
                "deleted_at": obj.deleted_at, "deleted_by": obj.deleted_by,
                "created_at": obj.created_at, "created_by": obj.created_by,
                "batch": obj.delete_batch,
                "off": _restore_block(obj) or "",
            })
    rows.sort(key=lambda r: (r["deleted_at"], r["obj"].pk), reverse=True)
    return rows


def _trash_match(row, q):
    ql = q.lower()
    parts = [row["label"], str(row["kind"]["one"]), str(row["obj"].pk)]
    for who in (row["created_by"], row["deleted_by"]):
        if who is not None:
            parts += [who.email, who.first_name, who.last_name]
    if ql.lstrip("#").isdigit() and ql.lstrip("#") == str(row["obj"].pk):
        return True
    return any(ql in (p or "").lower() for p in parts)


# A batch is one click: a member beside its assembly went with it, an assembly beside only its members was one delete.
def _trash_how(row, batch_rows):
    obj = row["obj"]
    if not row["batch"]:
        return "single"
    mates = [r for r in batch_rows if r is not row]
    if row["etype"] == "item" and any(r["etype"] == "assembly" and r["obj"].pk == obj.assembly_id for r in mates):
        return "with_assembly"
    if row["etype"] == "assembly" and all(r["etype"] == "item" and r["obj"].assembly_id == obj.pk for r in mates):
        return "single"
    return "multiple"


def _trash_bar(count):
    return [_fact(_("Deleted rows"), count)]


def _trash_count():
    return sum(_trash_model(t).all_objects.filter(deleted_at__isnull=False).count()
               for t in _TRASH_TYPES)


@login_required
@perms.require(admin=True)
def trash_list(request):
    _recall(request, "trash")
    q = (request.GET.get("q") or "").strip()
    rows = _trash_rows()
    total = len(rows)
    kinds = _entity_kinds()
    how = _("Delete method")
    hows = {"single": _("Delete single"), "multiple": _("Delete multiple"),
            "with_assembly": _("With assembly")}

    # The method keys are also their pill's class, state-<key>.
    type_options = [{"key": "type:%s" % t, "label": _kind(kinds, t)["many"],
                     "icon": _kind(kinds, t)["icon"], "group": _("Type")}
                    for t in _TRASH_TYPES] + [{"key": k, "label": label, "group": how} for k, label in hows.items()]
    filters = _row_filters(request, dates=[("deleted_at", _("Deleted on")),
                                           ("created_at", _("Created on"))])
    type_keys = [o["key"] for o in type_options]
    picked = _checked(request, "states", type_keys, type_keys, "trash")
    by_batch = {}
    for r in rows:
        by_batch.setdefault(r["batch"], []).append(r)
    for r in rows:
        r["how"] = _trash_how(r, by_batch[r["batch"]])
        r["how_label"] = hows[r["how"]]
    if len(picked) < len(type_options):
        keep = {k.split(":", 1)[1] for k in picked if k.startswith("type:")}
        rows = [r for r in rows if r["etype"] in keep and r["how"] in picked]

    # Off the same parsed values the panel renders, so the control and the filter cannot disagree.
    for group in filters["dates"]:
        lo, hi = group["from"], group["to"]
        if lo:
            rows = [r for r in rows if r[group["field"]].date().isoformat() >= lo]
        if hi:
            rows = [r for r in rows if r[group["field"]].date().isoformat() <= hi]
    if q:
        rows = [r for r in rows if _trash_match(r, q)]
    cols = _column_context(request, columns.trash(), table="trash")
    text = columns.text_key
    keys = {
        "subject": lambda r: text(r["label"]),
        "deleted": lambda r: r["deleted_at"],
        "deleted_by": lambda r: text(r["deleted_by"] and r["deleted_by"].email),
        "how": lambda r: text(r["how_label"]),
        "created": lambda r: r["created_at"],
        "created_by": lambda r: text(r["created_by"] and r["created_by"].email),
    }
    rows = _sorted(request, rows, cols, python_keys=keys, default="-deleted")
    page = _paginate(request, rows, "trash")
    ctx = {
        "page_obj": page, "q": q,
        "bar": _info_bar(request, _trash_bar(len(rows)), total, len(rows), type_options),
        "status_options": type_options,

        # A {key: bool} map, never a list: statusFilter reads Object.keys(), which on an array gives indices.
        "status_initial": {k: (k in picked) for k in type_keys},
        "restore_url": reverse("inventory:trash_restore_confirm"),
        **cols, **_filter_ctx(filters), **_section("trash"),
    }
    return render(request, "inventory/_trash_table.html" if request.htmx
                  else "inventory/trash_list.html", ctx)


@login_required
@perms.require(admin=True)
def trash_restore_confirm(request):
    tokens = list(dict.fromkeys(request.GET.getlist("sel")))
    deleted = Assembly.all_objects.filter(pk__in=_selected_assembly_ids(tokens),
                                          deleted_at__isnull=False).order_by("pk")
    trees = [node for node in map(_returning_contents, deleted) if node["items"] or node["piles"]]
    names = []
    for etype, _sep, sid in (t.partition(":") for t in tokens):
        obj = (_trash_model(etype).all_objects.filter(pk=int(sid)).first()
               if etype in _TRASH_TYPES and sid.isdigit() else None)
        names.append(entity_label(obj) if obj is not None else "")
    return render(request, "inventory/_restore_modal.html",
                  {"tokens": tokens, "count": len(tokens), "trees": trees, "names": names,
                   "bulk": request.GET.get("how") == "bulk"})


# Every refusal is re-checked here through _restore_block, never trusted from the page.
@login_required
@perms.require(admin=True)
@require_POST
def trash_restore(request):
    restored, refused = [], []
    contents = request.POST.get("mode") == "tree"
    picked = [t.partition(":") for t in dict.fromkeys(request.POST.getlist("sel"))]
    picked = sorted(((etype, sid) for etype, _sep, sid in picked
                     if etype in _TRASH_TYPES and sid.isdigit()),
                    key=lambda p: _RESTORE_ORDER.index(p[0]))
    for etype, sid in picked:
        obj = _trash_model(etype).all_objects.filter(
            pk=int(sid), deleted_at__isnull=False).first()
        if obj is None:
            continue
        block = _restore_block(obj)
        if block:
            refused.append(block)
            continue
        moved, before = _restore_home(obj)
        _restore_logged(obj)
        if moved:
            _log_move(obj, before)
        if isinstance(obj, Maintenance):
            _log_on_unit(obj, "unit_restored")
        if contents and isinstance(obj, Assembly):
            refused += _bring_back_contents(obj)
        restored.append(entity_label(obj))
    if len(restored) == 1:
        ok(request, _("%(name)s restored") % {"name": restored[0]})
    elif restored:
        ok(request, ngettext("%(n)d row restored", "%(n)d rows restored", len(restored)) % {"n": len(restored)})
    if len(refused) == 1:
        fail(request, refused[0])
    elif refused:
        fail(request, ngettext("%(n)d row not restored", "%(n)d rows not restored", len(refused))
             % {"n": len(refused)})
    if not restored and not refused:
        fail(request, _("Nothing restored"))
    return _hx_redirect(request, "inventory:trash_list")


# ---------------------------------------------------------------------------
# User management
# ---------------------------------------------------------------------------

# Counts ACTIVE admins only: a disabled one cannot log in to rescue the install.
def _last_admin(user):
    if not user.is_superuser:
        return False
    return not (get_user_model().objects
                .filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists())


# Drives both the greyed controls and the POST's re-check, so a crafted POST gets no further.
def _user_block(actor, target, action):
    if action == "grant" and not target.is_active:
        return _("Account is disabled")
    if target.pk == actor.pk and action in ("delete", "disable", "demote"):
        return _("Your own account")
    if action in ("delete", "disable", "demote") and _last_admin(target):
        return _("Only administrator left")
    return None


# What the grid shows: unlike User.level, a disabled account keeps its stored rungs here.
def _shown_rung(u, area, admin):
    if admin:
        return perms.Level.DELETE
    return perms.Level(getattr(u, perms.FIELD[area], perms.Level.NONE))


# Each <action>_off is the refusal's sentence, or "" when allowed: the greyed control shows it.
def _user_refusals(request, u, *actions):
    for action in actions:
        setattr(u, f"{action}_off", _user_block(request.user, u, action) or "")


# Forgot password and 2FA get a column and a filter group only while the feature is on.
def _user_extras():
    return {"forgot": mail.enabled(), "two_factor": two_factor.mode() != SystemSettings.TwoFactor.OFF}


# Each key is also its pill's class, state-<key>. locked maps emails to minutes left, paused holds pks.
def _user_status_options(locked, paused):
    extras = _user_extras()
    role, status, lock = _("Role"), _("Status"), _("Locked out")
    options = [
        {"key": "admin", "label": _("Admin"), "group": role, "q": Q(is_superuser=True)},
        {"key": "non_admin", "label": _("User"), "group": role, "q": Q(is_superuser=False)},
        {"key": "active", "label": _("Active"), "group": status, "q": Q(is_active=True)},
        {"key": "disabled", "label": _("Disabled"), "group": status, "q": Q(is_active=False)},
        {"key": "not_locked", "label": _("No"), "group": lock, "q": ~Q(email__in=locked)},
        {"key": "locked", "label": _("Yes"), "group": lock, "q": Q(email__in=locked)},
    ]
    if extras["forgot"]:
        forgot = _("Forgot password")
        options += [
            {"key": "forgot_allowed", "label": _("Allowed"), "group": forgot, "q": ~Q(pk__in=paused)},
            {"key": "forgot_not_allowed", "label": _("Not allowed"), "group": forgot, "q": Q(pk__in=paused)},
        ]
    if extras["two_factor"]:
        tfa = _("2FA")
        options += [
            {"key": "two_factor_on", "label": _("On"), "group": tfa, "q": ~Q(two_factor_secret="")},
            {"key": "two_factor_off", "label": _("Off"), "group": tfa, "q": Q(two_factor_secret="")},
        ]
    return options


def _user_bar(rows, locked, paused):
    counted = [(("active",), _("Active")), (("locked",), _("Locked out")), (("disabled",), _("Disabled")),
               (("admin",), _("Admins"))]
    return _keyed_bar(rows, _("Users"), _user_status_options(locked, paused), counted)


def _flag(cond):
    return Case(When(cond, then=Value(1)), default=Value(0), output_field=IntegerField())


@login_required
@perms.require(admin=True)
def user_list(request):
    _recall(request, "user")
    q = (request.GET.get("q") or "").strip()
    User = get_user_model()
    locked, paused = lockout.locked_out(), passwords.paused()

    # Each flag is also what its row's pill reads, so pill and sort cannot disagree.
    qs = User.objects.annotate(
        sort_status=_flag(Q(is_active=False)), sort_locked=_flag(Q(email__in=locked)),
        sort_forgot=_flag(Q(pk__in=paused)), sort_two_factor=_flag(~Q(two_factor_secret="")))
    if q:
        qs = qs.filter(_text_search_q(q, ["email", "first_name", "last_name", "search_text"]))
    schema = FieldSchema.fields_for(User)
    cols = _column_context(request, columns.user(**_user_extras()), custom_fields.column_options(schema),
                           table="user")
    options = _user_status_options(locked, paused)
    cond, status_cond, filter_ctx = _schema_filters(
        request, "user", schema, User.objects.values_list("field_values", flat=True), status=options)
    if cond is not None:
        qs = qs.filter(cond)
    counted = qs
    if status_cond is not None:
        qs = qs.filter(status_cond)
    qs = _sorted(request, qs, cols)
    page = _paginate(request, qs, "user")
    _attach_cf_cells(page, cols["extra_columns"], lambda _o: schema)
    for u in page:
        _user_refusals(request, u, "delete")
        u.perms_url = reverse("inventory:user_permissions", args=[u.pk])
        u.actions_url = reverse("inventory:user_actions", args=[u.pk])
        u.lock_left = _("%(n)d min") % {"n": locked[u.email]} if u.email in locked else ""
    ctx = {"page_obj": page, "q": q,
           "bar": _info_bar(request, _user_bar(counted, locked, paused), User.objects.count(),
                            page.paginator.count, options),
           "status_options": options,
           **cols, **filter_ctx, **_section("user"), **_import_button(request, "user")}
    return render(request, "inventory/_user_table.html" if request.htmx
                  else "inventory/user_list.html", ctx)


# A disabled field also ignores whatever is posted for it.
def _lock_field(field, block):
    if block:
        field.disabled = True


# The posted switch decides the levels: a demote posts them in the same save, compared to the stored rungs.
def _user_access_form(request, obj):
    grant = _user_block(request.user, obj, "grant")
    switch = grant or (_user_block(request.user, obj, "demote") if obj.is_superuser else None)
    admin = obj.is_superuser
    if request.method == "POST" and not switch:
        admin = request.POST.get("is_superuser") == "True"
    form = UserAccessForm(request.POST or None, initial={
        "is_superuser": obj.is_superuser,
        **{perms.FIELD[area]: int(_shown_rung(obj, area, admin)) for area, _label in perms.AREAS}})
    _lock_field(form.fields["is_superuser"], switch)
    for area, _label in perms.AREAS:
        field = form.fields[perms.FIELD[area]]

        # What choosing User brings back, as an admin's page shows the top rung instead.
        field.widget.attrs["data-own"] = getattr(obj, perms.FIELD[area])
        _lock_field(field, grant or admin)
    return form


# Never the email: it is the login, the one thing a copy must not carry over.
def _user_copy_initial(request):
    pk = request.GET.get("copy")
    src = get_user_model().objects.filter(pk=pk).first() if pk else None
    if src is None:
        return {}
    if request.method == "POST":
        return _copy_image_initial(src)
    return {"first_name": src.first_name, "last_name": src.last_name, **_copy_image_initial(src)}


# A failed send is its own red toast; the account change stands, the link is on the Actions tab.
def _password_link_sent(request, target, reason):
    if not mail.enabled():
        return
    try:
        passwords.send(target, reason)
    except mail.MailError as exc:
        fail(request, _("Email not sent: %(why)s") % {"why": exc})


@login_required
@perms.require(admin=True)
def user_create(request):
    form = UserCreateForm(request.POST or None, request.FILES or None,
                          initial=_user_copy_initial(request))
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_activity(obj, Verb.CREATED, "created")
        ok(request, _("%(name)s created") % {"name": obj.email})
        _password_link_sent(request, obj, passwords.CREATED)
        return _hx_redirect(request, "inventory:user_preview", pk=obj.pk)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/entity_form.html",
                  {"form": form, "instance": None, "title": _("New user"),
                   **_section("user")})


@login_required
@perms.require(admin=True)
def user_edit(request, pk):
    obj = get_object_or_404(get_user_model(), pk=pk)
    form = UserAdminForm(request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        _report_edit(request, obj, form)
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/entity_form.html",
                  {"form": form, "instance": obj,
                   "next": _next_url(request),
                   **_entity_page(obj, "edit")})


@login_required
@perms.require(admin=True)
def user_permissions(request, pk):
    obj = get_object_or_404(get_user_model(), pk=pk)
    form = _user_access_form(request, obj)
    if request.method == "POST" and form.is_valid():
        if form.changed_data:
            for name in form.changed_data:
                setattr(obj, name, form.cleaned_data[name])
            obj.save(update_fields=[*form.changed_data, "updated_at"])
        _report_edit(request, obj, form, _("Permissions saved"))
        return _hx_redirect(request, _next_url(request) or request.path)
    if request.method == "POST":
        fail(request, _("Check the form"))
    return render(request, "inventory/user_permissions.html", {
        "form": form, "obj": obj, **_entity_page(obj, "permissions")})


@login_required
@perms.require(admin=True)
def user_actions(request, pk):
    obj = get_object_or_404(get_user_model(), pk=pk)
    form = UserDisableForm(request.POST or None, initial={"disabled": not obj.is_active})

    # Only switching off can lock anybody out, so switching back on is never refused.
    _lock_field(form.fields["disabled"],
                _user_block(request.user, obj, "disable") if obj.is_active else None)
    if request.method == "POST" and form.is_valid():
        if form.changed_data:
            obj.is_active = not form.cleaned_data["disabled"]
            obj.save(update_fields=["is_active", "updated_at"])
            if not obj.is_active:
                obj.end_sessions()
        _report_edit(request, obj, form, (_("%(who)s enabled") if obj.is_active
                                          else _("%(who)s disabled")) % {"who": obj.email})
        return _hx_redirect(request, _next_url(request) or request.path)
    return render(request, "inventory/user_actions.html", {
        "form": form, "obj": obj,
        "lock_minutes": lockout.minutes_left(obj.email),
        "two_factor": two_factor.mode(),
        **_entity_page(obj, "actions"),
    })


# One per click, so its time runs from now and never from when the page was opened.
@login_required
@perms.require(admin=True)
@require_POST
def user_password_link(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    log_activity(target, Verb.EDITED, "password_link")
    ok(request, _("Link created"))
    return render(request, "inventory/_password_link.html",
                  {"obj": target, "password_link": passwords.link(target, passwords.CREATED)})


@login_required
@perms.require(admin=True)
@require_POST
def user_unlock(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    back = reverse("inventory:user_actions", args=[target.pk])
    if not lockout.minutes_left(target.email):
        ok(request, _("Nothing changed"))
        return _hx_redirect(request, back)
    lockout.unlock(target.email)
    log_activity(target, Verb.EDITED, "unlocked")
    ok(request, _("%(who)s unlocked") % {"who": target.email})
    return _hx_redirect(request, back)


@login_required
@perms.require(admin=True)
@require_POST
def user_two_factor_remove(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    back = reverse("inventory:user_actions", args=[target.pk])
    if not target.two_factor_secret:
        ok(request, _("Nothing changed"))
        return _hx_redirect(request, back)
    two_factor.reset(target)
    log_activity(target, Verb.EDITED, "two_factor_reset")

    # Your own session went with the rest: without logout the toast is saved into the deleted session, a 400.
    if target.pk == request.user.pk:
        logout(request)
        back = "login"
    ok(request, _("Two-factor authentication removed"))
    return _hx_redirect(request, back)


@login_required
@perms.require(admin=True)
def user_preview(request, pk):
    return _overview(request, "user", pk)


# Live rows only: the account's hard delete empties a trashed row's place, and its restore fills one in.
def _user_holdings(user):
    return (list(Assembly.objects.filter(assigned_user=user).order_by("pk"))
            + list(Item.objects.filter(assigned_user=user).select_related("blueprint").order_by("pk")))


# A member follows its assembly; a warehouse holds no due date, so Item.save drops it.
def _release_holdings(user, held):
    home = SystemSettings.load().default_item_location
    for obj in held:
        obj.assigned_location, obj.assigned_user = home, None
        obj.save()
        _log_move(obj, user)


# Trashed records too: a record the account alone maintained keeps it as typed text, a shared one just loses it.
def _unlist_maintainer(user):
    for m in Maintenance.all_objects.filter(maintainer_users=user):
        if m.maintainer == Maintenance.Maintainer.USERS and m.maintainer_users.count() == 1:
            m.maintainer, m.maintainer_other = Maintenance.Maintainer.OTHER, user.email
            m.save()
            fields = [gettext_noop("Maintainer"), gettext_noop("Other maintainer")]
        else:
            fields = [gettext_noop("Users")]
        log_activity(m, Verb.EDITED, "edited", **_bulk_params(fields, []))


@login_required
@perms.require(admin=True)
def user_delete(request, pk):
    target = get_object_or_404(get_user_model(), pk=pk)
    block = _user_block(request.user, target, "delete")
    if block:
        fail(request, block)
        return _hx_redirect(request, "inventory:user_list")
    held = _user_holdings(target)
    if request.method != "POST":
        return render(request, "inventory/_user_delete_modal.html", {
            "target": target, "held": held, "held_n": len(held),
            "home": SystemSettings.load().default_item_location})
    who = target.email
    with transaction.atomic():
        _release_holdings(target, held)
        _unlist_maintainer(target)
        log_activity(target, Verb.DELETED, "deleted")
        cleanup.purge_owned(target)
        target.delete()
    ok(request, _("%(name)s deleted") % {"name": who})
    return _hx_redirect(request, "inventory:user_list")


# ---------------------------------------------------------------------------
# Phone pages
# ---------------------------------------------------------------------------

# Signs in at /m/login/, so a stranger stays inside the installed app's scope.
_phone_login_required = login_required(login_url="phone_login")

_PHONE_ROWS = 5

# Yellow first: what can be scanned now, then what stock cannot cover, then what is done.
_PHONE_ASSIGN_ORDER = {"ready": 0, "short": 1, "in": 2}


def _phone_qr(route, pk):
    return {"phone_qr_url": reverse("open_on_phone") + "?" + urlencode({"to": reverse(route, args=[pk])})}


# Only a label's path is read, so one printed under another PUBLIC_URL still scans.
def _scanned(request, kind, code):
    model, route = LABELABLE[kind]
    code = (code or "").strip()
    digits = code.lstrip("#")
    pk = None
    if digits.isdigit():
        pk = int(digits)
    else:
        try:
            match = resolve(urlsplit(code).path)
            if match.view_name == route:
                pk = match.kwargs.get("pk")
        except Http404:
            pass
    found = (model.objects.select_related("blueprint", "assigned_location").filter(pk=pk).first()
             if pk else None)
    if found is None:
        shown = code[:80] or '""'
        if kind == "assembly":
            fail(request, _("%(code)s is not an assembly") % {"code": shown})
        else:
            fail(request, _("%(code)s is not an item") % {"code": shown})
    return found


# Digits matched anywhere in the ID, so 6 finds 56; past 18 digits the exact-match compare would overflow.
def _id_found(qs, q):
    digits = q.lstrip("#")
    if not digits.isdigit() or len(digits) > 18:
        return qs.none()
    return (qs.annotate(id_text=Cast("id", TextField())).filter(id_text__contains=digits)
            .order_by(Case(When(pk=int(digits), then=0), default=1), "-id")[:_PHONE_ROWS])


def _phone_found(request, rows, q, scan_url, empty):
    return render(request, "phone/_found.html", {"rows": rows, "q": q, "scan_url": scan_url, "empty": empty})


_PHONE_ITEM_JOINS = ("blueprint", "assigned_location", "assigned_user",
                     "assembly__assigned_location", "assembly__assigned_user")


def _phone_item_rows(items, route=""):
    rows = []
    for it in items:
        loc, owner = it.effective_assigned_location, it.effective_assigned_user
        rows.append({"pk": it.pk, "url": reverse(route, args=[it.pk]) if route else "",
                     "name": it.name, "id_note": _id_note(it), "icon": it.blueprint.kind_icon,
                     "sub": loc.name if loc else (owner.short_name if owner else ""),
                     "state": _item_state_key(it, not it.is_individual)})
    return rows


def _phone_open_list(request, title, open_url, find_url, id_label):
    return render(request, "phone/list.html", {"title": title, "open_url": open_url,
                                               "find_url": find_url, "id_label": id_label})


@_phone_login_required
def phone_home(request):
    user = request.user
    no_items = not user.can_view("items")
    rows = []
    for route, label, icon, off in (
            ("phone_item_list", _("Items"), "icons/lucide/item.html", no_items),
            ("phone_assembly_list", _("Assemblies"), "icons/lucide/assembly.html",
             not user.can_view("assemblies")),
            ("phone_assign_list", _("Assemblies - Add items"), "icons/lucide/assembly.html",
             not user.can_view("assemblies")),
            ("phone_invoice_list", _("Invoices - Add items"), "icons/lucide/invoice.html",
             not user.can_view("invoices"))):
        rows.append({"url": reverse(route), "name": label, "icon": icon, "off": off})
    return render(request, "phone/home.html", {"rows": rows})


def _phone_record(request, obj, title, back_route):
    return render(request, "phone/record.html", {"obj": obj, "rows": _rec_rows(obj),
                                                 "title": title, "back_url": reverse(back_route)})


def _viewable_items(user):
    items = Item.objects.all() if user.can_view("items") else Item.objects.none()
    return items.select_related(*_PHONE_ITEM_JOINS)


@_phone_login_required
def phone_item_list(request):
    return _phone_open_list(request, _("Items"), reverse("phone_item_open"), reverse("phone_item_find"),
                            _("Item ID"))


@_phone_login_required
def phone_item_find(request):
    q = (request.GET.get("q") or "").strip()
    items = _id_found(_viewable_items(request.user), q) if q else Item.objects.none()
    return _phone_found(request, _phone_item_rows(items, "phone_item"), q, "", _("Nothing matches."))


@_phone_login_required
def phone_item_open(request):
    item = _scanned(request, "item", request.GET.get("code"))
    return redirect("phone_item", pk=item.pk) if item else redirect("phone_item_list")


@_phone_login_required
def phone_item(request, pk):
    return _phone_record(request, _rec_object("item", pk), _("Items"), "phone_item_list")


def _phone_assembly_find(request, route):
    q = (request.GET.get("q") or "").strip()
    qs = Assembly.objects.select_related("blueprint")
    shown = list(_id_found(qs, q)) if q else []
    rows = [{"url": reverse(route, args=[a.pk]), "name": a.name, "id_note": _id_note(a),
             "sub": a.blueprint.name, "icon": "icons/lucide/assembly.html", "state": a.status}
            for a in shown]
    return _phone_found(request, rows, q, "", _("Nothing matches."))


def _phone_assembly_open(request, route, back_route):
    assembly = _scanned(request, "assembly", request.GET.get("code"))
    return redirect(route, pk=assembly.pk) if assembly else redirect(back_route)


@_phone_login_required
@perms.require("assemblies")
def phone_assembly_list(request):
    return _phone_open_list(request, _("Assemblies"), reverse("phone_assembly_open"),
                            reverse("phone_assembly_find"), _("Assembly ID"))


@_phone_login_required
@perms.require("assemblies")
def phone_assembly_find(request):
    return _phone_assembly_find(request, "phone_assembly")


@_phone_login_required
@perms.require("assemblies")
def phone_assembly_open(request):
    return _phone_assembly_open(request, "phone_assembly", "phone_assembly_list")


@_phone_login_required
@perms.require("assemblies")
def phone_assembly(request, pk):
    return _phone_record(request, _rec_object("assembly", pk), _("Assemblies"), "phone_assembly_list")


@_phone_login_required
@perms.require("assemblies")
def phone_assign_list(request):
    return _phone_open_list(request, _("Assemblies - Add items"), reverse("phone_assign_list_open"),
                            reverse("phone_assign_list_find"), _("Assembly ID"))


@_phone_login_required
@perms.require("assemblies")
def phone_assign_list_find(request):
    return _phone_assembly_find(request, "phone_assign")


@_phone_login_required
@perms.require("assemblies")
def phone_assign_list_open(request):
    return _phone_assembly_open(request, "phone_assign", "phone_assign_list")


def _phone_assign_ctx(request, assembly, ask=None):
    rows, _complete = _assembly_checklist(assembly)
    done, total = _build_progress(rows)
    for r in rows:
        r["state"] = "in" if r["complete"] else _checklist_state(r)
    rows.sort(key=lambda r: _PHONE_ASSIGN_ORDER[r["state"]])
    return {"obj": assembly, "rows": rows, "done": done, "total": total, "ask": ask,
            "page_url": reverse("phone_assign", args=[assembly.pk]),
            "scan_url": reverse("phone_assign_scan", args=[assembly.pk]),
            "find_url": reverse("phone_assign_find", args=[assembly.pk]),
            "id_label": _("Item ID"), "scan_off": not request.user.can_edit("assemblies")}


@_phone_login_required
@perms.require("assemblies")
def phone_assign(request, pk):
    assembly = get_object_or_404(Assembly.objects.select_related("blueprint"), pk=pk)
    return render(request, "phone/_assembly_region.html" if request.htmx else "phone/assembly.html",
                  _phone_assign_ctx(request, assembly))


@_phone_login_required
@perms.require("assemblies", perms.Level.EDIT)
@require_POST
def phone_assign_scan(request, pk):
    assembly = get_object_or_404(Assembly.objects.select_related("blueprint"), pk=pk)
    ask = None
    if "amount" in request.POST:
        item = (Item.objects.select_related("blueprint", "assigned_location")
                .filter(pk=request.POST.get("item") or 0).first())
        if item is None:
            fail(request, _("Item not found"))
        else:
            _add_to_assembly(request, assembly, item, request.POST.get("amount"))
    else:
        item = _scanned(request, "item", request.POST.get("code"))
        if item is not None and item.is_individual:
            _add_to_assembly(request, assembly, item, None)
        elif item is not None:
            refusal, short = _add_check(assembly, item)
            if refusal:
                fail(request, refusal)
            else:
                onhand = item.quantity or Decimal("0")
                ask = {"item": item, "suggest": plain_qty(min(onhand, short))}
    return render(request, "phone/_assembly_region.html",
                  _phone_assign_ctx(request, assembly, ask))


@_phone_login_required
@perms.require("assemblies", perms.Level.EDIT)
def phone_assign_find(request, pk):
    assembly = get_object_or_404(Assembly.objects.select_related("blueprint"), pk=pk)
    q = (request.GET.get("q") or "").strip()
    items = Item.objects.none()
    if q:
        rows, _complete = _assembly_checklist(assembly)
        items = _addable_missing(rows)
        items = _id_found(items.select_related(*_PHONE_ITEM_JOINS), q)
    return _phone_found(request, _phone_item_rows(items), q, reverse("phone_assign_scan", args=[pk]),
                        _("No item you can add matches."))


@_phone_login_required
@perms.require("invoices")
def phone_invoice_list(request):
    q = (request.GET.get("q") or "").strip()
    qs = Invoice.objects.select_related("supplier", "customer")
    rows = []
    for inv in (_id_found(qs, q) if q else qs.none()):
        rows.append({"url": reverse("phone_invoice", args=[inv.pk]), "name": inv.display_name,
                     "id_note": _id_note(inv), "sub": "%s, %s" % (inv.party.name, day(inv.date)),
                     "right": inv.get_delivery_display(), "state": inv.delivery,
                     "icon": "icons/lucide/invoice.html"})
    ctx = {"rows": rows, "q": q, "title": _("Invoices - Add items"), "placeholder": _("Invoice ID")}
    return render(request, "phone/_rows.html" if request.htmx else "phone/list.html", ctx)


def _phone_invoice_ctx(request, invoice, ask=None):
    lines, kinds = [], set()
    for r in _line_rows(invoice):
        ln, bp = r["line"], r["line"].blueprint
        kinds.add(ln.kind)
        lines.append({"pk": ln.pk, "name": ln.label,
                      "qty": None if r["qty_fixed"] else ln.qty,
                      "unit": bp.unit if bp and not bp.is_individual else "",
                      "icon": r["icon"], "price": ln.unit_price,
                      "calculated": r["price_calculated"], "state": r["stock"]})
    total = sum(_invoice_sums(invoice).values(), Decimal("0"))
    return {"obj": invoice, "lines": lines, "ask": ask,
            "page_url": reverse("phone_invoice", args=[invoice.pk]),
            "scan_url": reverse("phone_invoice_scan", args=[invoice.pk]),
            "find_url": reverse("phone_invoice_find", args=[invoice.pk]),
            "price_url": reverse("phone_invoice_price", args=[invoice.pk]),
            "add_url": reverse("phone_invoice_add", args=[invoice.pk]),
            "scan_extra": "phone/_invoice_extras.html",
            "has_shipping": InvoiceLine.Kind.SHIPPING in kinds, "has_vat": InvoiceLine.Kind.VAT in kinds,
            "default_vat_rate": SystemSettings.load().default_vat_rate,
            "total_bar": {"buttons": [], "facts": [_fact(_("Total"), price(total), total=True)]},
            "id_label": _("Item or assembly ID") if invoice.is_sale else _("Item ID"),
            "scan_off": not request.user.can_edit("invoices")}


@_phone_login_required
@perms.require("invoices")
def phone_invoice(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    return render(request, "phone/_invoice_region.html" if request.htmx else "phone/invoice.html",
                  _phone_invoice_ctx(request, invoice))


# A label's URL names its kind; bare digits are an item ID, as the box asks for.
def _scanned_kind(code):
    try:
        match = resolve(urlsplit((code or "").strip()).path)
    except Http404:
        return "item"
    return "assembly" if match.view_name == LABELABLE["assembly"][1] else "item"


@_phone_login_required
@perms.require("invoices", perms.Level.EDIT)
@require_POST
def phone_invoice_scan(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    sale = invoice.is_sale
    piles = _sale_lots("") if sale else _lot_piles()
    ask = None
    if "amount" in request.POST:
        lot = request.POST.get("item") or ""
        if not piles.filter(pk=int(lot) if lot.isdigit() else 0).exists():
            fail(request, _("Item not found"))
        else:
            _add_line(request, invoice, _LOT_TAB, amount=_decimal_or_none(request.POST.get("amount")),
                      lot=int(lot))
        return render(request, "phone/_invoice_region.html", _phone_invoice_ctx(request, invoice))

    code = request.POST.get("code")
    if _scanned_kind(code) == "assembly":
        found = _scanned(request, "assembly", code)
        if found is not None and not sale:
            fail(request, _off_tab(invoice))
        elif found is not None and not _sale_assemblies("").filter(pk=found.pk).exists():
            fail(request, _("Already sold") if found.sale_line_id else _("Not completed"))
        elif found is not None:
            _add_line(request, invoice, _ASSEMBLY_TAB, picked=[found.pk])
        return render(request, "phone/_invoice_region.html", _phone_invoice_ctx(request, invoice))

    item = _scanned(request, "item", code)
    if item is not None and not item.is_individual:
        pile = piles.select_related("blueprint").filter(pk=item.pk).first()
        room = (pile.stock if sale else pile.room) if pile is not None else Decimal("0")
        if room > 0:
            ask = {"item": pile, "room": room}
        elif sale:
            fail(request, _("%(lot)s has none on hand") % {"lot": item.display_name})
        else:
            fail(request, _("%(lot)s is fully invoiced") % {"lot": item.display_name})
    elif item is not None and sale and not _sale_candidates("").filter(pk=item.pk).exists():
        fail(request, _("Already sold") if item.sale_line_id else _("In an assembly, which is sold whole"))
    elif item is not None and not sale and not _line_candidates(invoice, "").filter(pk=item.pk).exists():
        # Checked here: _add_line could only say "Nothing picked" about a claimed row.
        line = item.invoice_line
        if line is not None and line.invoice_id == invoice.pk:
            fail(request, _("Already on this invoice"))
        elif line is not None:
            fail(request, _("Already on %(inv)s") % {"inv": line.invoice.display_name})
        else:
            fail(request, _("Already on an invoice"))
    elif item is not None:
        _add_line(request, invoice, InvoiceLine.Kind.EXISTING, picked=[item.pk])
    return render(request, "phone/_invoice_region.html", _phone_invoice_ctx(request, invoice, ask))


@_phone_login_required
@perms.require("invoices", perms.Level.EDIT)
@require_POST
def phone_invoice_price(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    _update_line(request, invoice)
    return render(request, "phone/_invoice_region.html", _phone_invoice_ctx(request, invoice))


@_phone_login_required
@perms.require("invoices", perms.Level.EDIT)
@require_POST
def phone_invoice_add(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    kind = request.POST.get("kind")
    if kind in (InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT):
        _add_line(request, invoice, kind, paid=round_price(_decimal_or_none(request.POST.get("unit_price"))),
                  calculated="calculated" in request.POST,
                  vat_rate=_decimal_or_none(request.POST.get("vat_rate")))
    return redirect("phone_invoice", pk=invoice.pk)


@_phone_login_required
@perms.require("invoices", perms.Level.EDIT)
@require_POST
def phone_invoice_remove(request, pk, line):
    invoice = get_object_or_404(Invoice, pk=pk)
    _remove_lines(request, invoice, [line])
    return redirect("phone_invoice", pk=invoice.pk)


# What the Link existing tabs list: on a purchase, individual stock no invoice has claimed and lots with room left;
# on a sale, unsold stock outside assemblies, lots with stock, and completed assemblies.
@_phone_login_required
@perms.require("invoices", perms.Level.EDIT)
def phone_invoice_find(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    q = (request.GET.get("q") or "").strip()
    rows = []
    if q and invoice.is_sale:
        linkable = Q(pk__in=_sale_candidates("").values("pk")) | Q(pk__in=_sale_lots("").values("pk"))
        rows = _phone_item_rows(_id_found(Item.objects.filter(linkable).select_related(*_PHONE_ITEM_JOINS), q))

        # Posted as the assembly's page URL, as its label holds, so the scan cannot read it as an item ID.
        for a in _id_found(_sale_assemblies(""), q):
            place = a.assigned_location or a.assigned_user
            rows.append({"pk": a.pk, "code": reverse(LABELABLE["assembly"][1], args=[a.pk]),
                         "name": a.display_name, "id_note": _id_note(a), "icon": "icons/lucide/assembly.html",
                         "sub": _place_name(place), "state": a.status})
    elif q:
        linkable = (Q(pk__in=_line_candidates(invoice, "").values("pk"))
                    | Q(pk__in=_lot_candidates("").values("pk")))
        rows = _phone_item_rows(_id_found(Item.objects.filter(linkable).select_related(*_PHONE_ITEM_JOINS), q))
    return _phone_found(request, rows, q, reverse("phone_invoice_scan", args=[pk]),
                        _("No item you can add matches."))
