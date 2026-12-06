# ---------------------------------------------------------------------------
# Custom fields: the schema, the values, and the rules over both.
# A schema belongs to the type of a thing, never to one row.
# It lives on a blueprint (custom_fields) or on a FieldSchema row shared by a reference type.
# ---------------------------------------------------------------------------

import datetime
import re

from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

TYPES = ("text", "checkbox", "radio", "dropdown", "date")

# Renderers and validators test these, never type names.
HAS_OPTIONS = ("radio", "dropdown")
FILTERABLE = ("checkbox", "radio", "dropdown", "date")

# Security: a key is written into Alpine expressions, so anything wider is script injection.
KEY_RE = re.compile(r"[a-z0-9_]+")


def type_labels():
    return {"text": _("Text"), "checkbox": _("Checkbox"), "radio": _("Radio"),
            "dropdown": _("Dropdown"), "date": _("Date")}


# A date value is stored as ISO text, so it sorts and compares as a date would.
def as_date(value):
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value or "").strip())
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Definitions
# ---------------------------------------------------------------------------

# An existing key is kept, so renaming a label leaves stored values intact.
def parse_definitions(raw):
    import json

    try:
        data = json.loads(raw or "[]")
    except (json.JSONDecodeError, TypeError):
        return None, _("Invalid custom fields")
    if not isinstance(data, list):
        return None, _("Invalid custom fields")

    cleaned = []
    used_keys = set()
    for entry in data:
        if not isinstance(entry, dict):
            continue
        label = str(entry.get("label") or "").strip()
        if not label:
            return None, _("Every field needs a label")
        ftype = entry.get("type")
        if ftype not in TYPES:
            ftype = "text"
        key = str(entry.get("key") or "").strip()

        # Only a forged post sends one: every key the app hands out comes from the line below.
        if key and not KEY_RE.fullmatch(key):
            return None, _("Invalid custom fields")
        key = key or slugify(label).replace("-", "_")
        if not key:
            key = f"field_{len(cleaned) + 1}"
        base, n = key, 2
        while key in used_keys:
            key, n = f"{base}_{n}", n + 1
        used_keys.add(key)
        options = []
        if ftype in HAS_OPTIONS:
            options = [str(o).strip() for o in (entry.get("options") or []) if str(o).strip()]
            if any(o.lower() == "none" for o in options):
                return None, _('%(label)s cannot have a "None" option') % {"label": label}
        unique = bool(entry.get("unique")) and ftype == "text"
        cleaned.append({
            "key": key, "label": label, "type": ftype, "options": options, "unique": unique,
        })
    return cleaned, None


# Everything that changes what a value means or whether it validates; nothing presentational.
def definition_signature(fields):
    return [
        (f.get("key"), f.get("label"), f.get("type"), tuple(f.get("options") or []),
         bool(f.get("unique")))
        for f in (fields or [])
    ]


# ---------------------------------------------------------------------------
# Values
# ---------------------------------------------------------------------------

def coerce(field, raw_val):
    ftype = field.get("type")
    if ftype == "checkbox":
        return bool(raw_val)
    if ftype in HAS_OPTIONS:
        opts = field.get("options") or []
        val = str(raw_val).strip() if raw_val not in (None, "") else ""
        return val if val in opts else ""
    if ftype == "date":
        day = as_date(raw_val)
        return day.isoformat() if day else ""
    return str(raw_val).strip() if raw_val is not None else ""


def parse_values(fields, raw, dup_check=None):
    import json

    try:
        data = json.loads(raw or "{}")
    except (json.JSONDecodeError, TypeError):
        return None, _("Invalid custom field values")
    if not isinstance(data, dict):
        return None, _("Invalid custom field values")
    return values_from(fields, data, dup_check=dup_check)


def values_from(fields, data, dup_check=None):
    cleaned = {}
    duplicate = []
    for f in fields or []:
        key = f.get("key")
        if not key:
            continue
        val = coerce(f, data.get(key))

        # coerce blanks a date it cannot read, which would quietly drop what was typed.
        if f.get("type") == "date" and not val and str(data.get(key) or "").strip():
            return None, _("Invalid date in %(field)s") % {"field": f.get("label") or key}
        cleaned[key] = val
        if (f.get("type") == "text" and f.get("unique") and val
                and dup_check is not None and dup_check(key, val)):
            duplicate.append(f.get("label") or key)
    if duplicate:
        return None, _("%(fields)s already used") % {"fields": ", ".join(duplicate)}
    return cleaned, None


# Every row of a batch would get the same value, so a unique field must be left blank.
def batch_clash(fields, values):
    for f in fields or []:
        if f.get("type") == "text" and f.get("unique") and (values or {}).get(f.get("key")):
            return _("%(field)s must be unique") % {"field": f.get("label") or f.get("key")}
    return None


# A copy starts without unique values: its source still holds them.
def without_unique(fields, values):
    unique = {f.get("key") for f in fields or [] if f.get("type") == "text" and f.get("unique")}
    return {k: v for k, v in (values or {}).items() if k not in unique}


# The keys an edit turned into a date from another type: their stored values may not read as one.
def became_date(old, new):
    was = {f.get("key"): f.get("type") for f in old or []}
    return {f["key"] for f in new or [] if f.get("type") == "date" and f["key"] in was and was[f["key"]] != "date"}


def clear_non_dates(objects, keys):
    for obj in objects:
        vals = dict(obj.field_values or {})
        for k in keys:
            if k in vals:
                vals[k] = coerce({"type": "date"}, vals[k])
        if vals != (obj.field_values or {}):
            obj.field_values = vals
            obj.save()


def objects_with_values(queryset, keys):
    keys = set(keys)
    return [
        obj for obj in queryset
        if any((obj.field_values or {}).get(k) not in (None, "", False) for k in keys)
    ]


def purge_values(objects, keys):
    for obj in objects:
        vals = obj.field_values or {}
        for k in keys:
            vals.pop(k, None)
        obj.field_values = vals
        obj.save()


# Changing this needs a data migration: search_text is only rebuilt when a row is saved.
def build_search_text(field_values):
    out = []
    for v in (field_values or {}).values():
        # Checkboxes skipped, or "No" would match every unchecked row.
        if isinstance(v, bool):
            continue
        if v not in (None, ""):
            out.append(str(v))
    return " ".join(out)


# ---------------------------------------------------------------------------
# Display
# ---------------------------------------------------------------------------

def value_facts(fields, values):
    from core.templatetags.formatting import day

    out = []
    for f in fields or []:
        val = (values or {}).get(f.get("key"))
        if f.get("type") == "checkbox":
            val = _("Yes") if val else _("No")
        elif f.get("type") == "date":
            val = day(as_date(val))
        out.append({
            "label": f.get("label") or f.get("key"),
            "value": "" if val in (None, "") else str(val),
        })
    return out


def column_options(fields):
    return [
        {"key": f.get("key"), "label": f.get("label") or f.get("key")}
        for f in fields or [] if f.get("key")
    ]


def value_keys(fields):
    return [f["key"] for f in fields or []
            if f.get("key") and f.get("type") in HAS_OPTIONS and not f.get("options")]


def used_values(rows, keys):
    if not keys:
        return {}
    found = {k: {} for k in keys}
    for values in rows:
        for k, seen in found.items():
            v = (values or {}).get(k)
            if v is None or v == "":
                continue

            # Kept exactly as stored: the filter clause matches on it.
            seen.setdefault(str(v), v)
    return {k: [seen[s] for s in sorted(seen, key=_sort_value)] for k, seen in found.items()}


def _sort_value(text):
    try:
        n = float(text)
    except ValueError:
        return (1, 0.0, text.lower())

    # "nan" parses, and compares false against every number, which would leave the sort arbitrary.
    return (0, n, "") if n == n else (1, 0.0, text.lower())


def filter_options(fields, used=None):
    used = used or {}
    groups = []
    for f in fields or []:
        key, ftype = f.get("key"), f.get("type")
        if not key or ftype not in FILTERABLE:
            continue

        # A date narrows by its From and To bounds, which the view reads off the request.
        if ftype == "date":
            groups.append({"key": key, "label": f.get("label") or key, "on_key": "cf:%s:on" % key,
                           "options": [], "date": True})
            continue
        if ftype == "checkbox":
            vals = [(True, _("Yes")), (False, _("No"))]
        else:
            declared = [(o, o) for o in (f.get("options") or [])]
            vals = declared or [(v, str(v)) for v in used.get(key) or ()]

        # Keyed by index, never option text, so a comma or colon cannot break the states CSV.
        opts = [{"key": "cf:%s:%s" % (key, i), "val": v, "label": lbl}
                for i, (v, lbl) in enumerate(vals)]

        # Always a None box, or a picked value silently hides rows saved before the field existed.
        opts.append({"key": "cf:%s:x" % key, "val": None, "label": _("None"), "blank": True})
        groups.append({"key": key, "label": f.get("label") or key,
                       "on_key": "cf:%s:on" % key, "options": opts})
    return groups


# First wins, so a key's column and its filter group describe the same field.
def merge_definitions(schemas):
    out = {}
    for fields in schemas:
        for f in fields or []:
            if f.get("key") and f["key"] not in out:
                out[f["key"]] = f
    return list(out.values())


def merge_column_options(schemas):
    out = {}
    for fields in schemas:
        for opt in column_options(fields):
            out.setdefault(opt["key"], dict(opt))
    return list(out.values())
