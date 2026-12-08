# ---------------------------------------------------------------------------
# Every table's columns, and how each one sorts.
# One column is one dict, read by the header, the Show columns picker, order() and the row template.
# A sort is an ORM path or an annotation, never an expression: derived ones are annotated in the view.
# Where no SQL expression exists (a Python list, or python_keys), sort is only a flag the view maps.
# ---------------------------------------------------------------------------

from django.db.models import Case, DecimalField, F, Func, TextField, Value, When
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast, NullIf
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

# A group's columns must be contiguous in a table, or the picker prints its heading twice.
GROUP_GENERAL = _("General")
GROUP_CUSTOM = _("Custom fields")


# Renaming a key hides that column for everyone who had ticked it.
def col(key, label, sort=None, default=True, css="", custom=False, blank=False, fixed=False,
        group=GROUP_GENERAL):
    return {"key": key, "label": label, "sort": sort, "default": default,
            "css": css, "custom": custom, "blank": blank, "fixed": fixed, "group": group}


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------

def _id():
    return col("id", _("ID"), sort="id", css="col-id", fixed=True)


def _thumb():
    return col("thumb", _("Thumbnail"), css="col-thumb")


# _assigned_cells.html must match this order; the view annotates both with _with_assigned.
def _assigned(due=False):
    cols = [col("assigned_on", _("Assigned on"), sort="assigned_at", css="col-date")]
    if due:
        cols.append(col("due_date", _("Due date"), sort="due_date", css="col-date"))
    return cols + [col("assigned_by", _("Assigned by"), sort="assigned_by_email")]


# _created_cells.html must match this order (unchecked), and the by columns need select_related.
def _created():
    return [
        col("created", _("Created on"), sort="created_at", css="col-date"),
        col("created_by", _("Created by"), sort="created_by__email"),
        col("updated", _("Edited on"), sort="updated_at", css="col-date"),
        col("updated_by", _("Edited by"), sort="updated_by__email"),
    ]


def _money(label, currency):
    return f"{label} ({currency})" if currency else label


# Declared last of the built-ins, so General stays contiguous.
def _status(sort="sort_status"):
    return col("status", _("Status"), sort=sort, css="col-status")


# ---------------------------------------------------------------------------
# Per table
# ---------------------------------------------------------------------------

def category():
    return [_id(), _thumb(), col("name", _("Name"), sort="name"), *_created()]


def partner():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("role", _("Role"), sort="role"),
        *_created(),
    ]


def location():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("warehouse", _("Warehouse"), sort="warehouse"),
        col("address", _("Address"), sort="address", blank=True),
        col("latitude", _("Latitude"), sort="latitude", css="col-num"),
        col("longitude", _("Longitude"), sort="longitude", css="col-num"),
        *_created(),
    ]


def customer():
    return [_id(), _thumb(), col("name", _("Name"), sort="name"), *_created()]


def item(lot=False):
    cols = [_id(), _thumb(), col("name", _("Name"), sort="name")]
    if lot:
        cols.append(col("quantity", _("Quantity"), sort="quantity", css="col-num"))
    cols += [
        col("blueprint", _("Blueprint"), sort="blueprint__name"),
        col("category", _("Category"), sort="blueprint__category__name"),
        col("manufacturer", _("Manufacturer"), sort="blueprint__manufacturer__name"),
    ]
    if not lot:
        cols += [col("assembly", _("In assembly"), sort="assembly__name"),
                 col("customer", _("Customer"), sort="sort_customer")]
    cols += [
        col("assigned", _("Assigned to"), sort="sort_assigned"),
        *_assigned(due=not lot),
    ]
    return cols + _created()


def location_stock():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("quantity", _("Quantity"), sort="quantity", css="col-num"),
        col("blueprint", _("Blueprint"), sort="blueprint"),
        col("category", _("Category"), sort="category"),
        col("customer", _("Customer"), sort="customer"),
        col("assembly", _("In assembly"), sort="assembly"),
        col("assigned", _("Assigned to"), sort="assigned"),
        *_assigned(),
        *_created(),
    ]


def item_blueprint(unit=False):
    cols = [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("category", _("Category"), sort="category__name"),
        col("manufacturer", _("Manufacturer"), sort="manufacturer__name"),
    ]
    if unit:
        cols.append(col("unit", _("Unit"), sort="unit"))
    cols += [
        col("supplier", _("Supplier"), sort="sort_supplier"),
        col("used_by", _("Used by"), sort="used_by", css="col-num"),
        col("stock", _("In stock"), sort="stock", css="col-num"),
        col("min_stock", _("Min. stock"), sort="min_stock", css="col-num"),
        col("fields", _("Custom fields"), sort="field_count", css="col-num"),
        *_created(),
    ]
    return cols


def blueprint_material(amount=False):
    cols = [_id(), _thumb(), col("item_blueprint", _("Item blueprint"), sort="name")]
    if amount:
        cols.append(col("amount", _("Amount"), sort="amount", css="col-amount"))
    return cols + [col("category", _("Category"), sort="category__name"),
                   col("unit", _("Unit"), sort="unit")]


def costing(currency=""):
    return [
        # Still keyed name: the table's column choice is saved, and a new key would hide this column.
        _id(), _thumb(), col("name", _("Item blueprint"), sort="name"),
        col("unit", _("Unit"), sort="unit"),
        col("needed", _("Needed"), sort="needed", css="col-num"),
        col("stock", _("In stock"), sort="stock", css="col-num"),
        col("supplier", _("Supplier"), sort="supplier"),
        col("code", _("Supplier code"), sort="code"),
        col("unit_price", _money(_("Unit price"), currency), sort="unit_price", css="col-num"),
        col("total", _money(_("Total price"), currency), sort="total", css="col-num"),
        col("lead", _("Lead time (d)"), sort="lead", css="col-num"),
    ]


def order_list(currency=""):
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("unit", _("Unit"), sort="unit"),
        col("supplier", _("Supplier"), sort="supplier"),
        col("code", _("Supplier code"), sort="code"),
        col("stock", _("In stock"), sort="stock", css="col-num"),
        col("on_order", _("On order"), sort="on_order", css="col-num"),
        col("to_order", _("To order"), sort="to_order", css="col-num"),
        col("unit_price", _money(_("Unit price"), currency), sort="unit_price", css="col-num"),
        col("total", _money(_("Total price"), currency), sort="total", css="col-num"),
        col("lead", _("Lead time (d)"), sort="lead", css="col-num"),
        col("source", _("Source"), sort="source"),
    ]


def checklist():
    return [
        _id(), _thumb(), col("item_blueprint", _("Item blueprint"), sort="item_blueprint"),
        col("needed", _("Needed"), sort="needed", css="col-num"),
        col("remaining", _("Remaining"), sort="remaining", css="col-num"),
        col("available", _("Available"), sort="available", css="col-num"),
    ]


def stock_pick():
    return [_id(), _thumb(), col("item", _("Item"), sort="name"),
            col("item_blueprint", _("Item blueprint"), sort="blueprint__name"),
            col("quantity", _("Quantity"), sort="quantity", css="col-num"),
            col("category", _("Category"), sort="blueprint__category__name"),
            col("customer", _("Customer"), sort="customer__name"),
            col("assigned", _("Assigned to"), sort="sort_assigned")]


def members():
    return [
        _id(), _thumb(), col("item", _("Item"), sort="item"),
        col("quantity", _("Quantity"), sort="quantity", css="col-num"),
        col("item_blueprint", _("Item blueprint"), sort="item_blueprint"),
        col("category", _("Category"), sort="category"),
        col("customer", _("Customer"), sort="customer"),
        col("assigned", _("Assigned to"), sort="assigned"),
        col("fit", _("On blueprint"), sort="fit", css="col-status"),
    ]


def assembly():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("blueprint", _("Blueprint"), sort="blueprint__name"),
        col("customer", _("Customer"), sort="customer__name"),
        col("manufacturer", _("Manufacturer"), sort="manufacturer__name"),
        col("assigned", _("Assigned to"), sort="sort_assigned"),
        col("progress", _("Items assigned"), sort="progress", css="col-num"),
        *_assigned(due=True),
        *_created(),
        _status(sort="status"),
    ]


def assembly_blueprint(currency=""):
    price = _("Price per one")
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("assemblies", _("Used by"), sort="assembly_count", css="col-num"),
        col("buildable", _("Available to build"), sort="buildable", css="col-num"),
        col("min_buildable", _("Min. available to build"), sort="min_buildable", css="col-num"),
        col("materials", _("Item blueprints"), sort="material_count", css="col-num"),
        col("suppliers", _("Suppliers needed"), sort="suppliers", css="col-num"),
        col("cost", f"{price} ({currency})" if currency else price, sort="cost", css="col-num"),
        *_created(),
    ]


def invoice(currency=""):
    return [
        _id(), _thumb(),
        col("name", _("Name"), sort="name", blank=True),
        col("type", _("Type"), sort="type", css="col-status"),
        col("supplier", _("Supplier"), sort="supplier__name"),
        col("customer", _("Customer"), sort="customer__name"),
        col("lines", _("Items"), sort="line_count", css="col-num"),
        col("total", _money(_("Total"), currency), sort="sort_total", css="col-num"),
        col("date", _("Invoice date"), sort="date", css="col-date"),
        *_created(),
        col("payment", _("Payment"), sort="sort_payment", css="col-status"),
        col("delivery", _("Delivery"), sort="sort_delivery", css="col-status"),
    ]


def invoice_line(currency=""):
    return [
        col("id", pgettext_lazy("sequence", "Order"), sort="id", css="col-id"), _thumb(),
        col("item_blueprint", _("Item blueprint"), sort="item_blueprint"),
        col("stock", _("Stock"), sort="stock", css="col-status"),
        col("quantity", _("Quantity"), sort="quantity"),
        col("unit_price", _money(_("Unit price"), currency), sort="unit_price"),
        col("total", _money(_("Total"), currency), sort="total"),
    ]


def invoice_blueprint(currency=""):
    return [
        _id(), _thumb(), col("item_blueprint", _("Item blueprint"), sort="name"),
        col("category", _("Category"), sort="category__name"),
        col("unit_price", _money(_("Unit price"), currency), sort="base_price"),
        col("total", _("Total"), sort="total"),
        col("stock", _("In stock"), sort="stock"),
    ]


def invoice_stock(currency=""):
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("item_blueprint", _("Item blueprint"), sort="blueprint__name"),
        col("category", _("Category"), sort="blueprint__category__name"),
        col("unit_price", _money(_("Unit price"), currency), sort="base_price"),
        col("assembly", _("In assembly"), sort="assembly__name"),
        col("assigned", _("Assigned to"), sort="sort_assigned"),
    ]


# A sale's pickers: no catalog price, which is what suppliers charge, and no members, which leave with their assembly.
def invoice_sale_stock():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("item_blueprint", _("Item blueprint"), sort="blueprint__name"),
        col("category", _("Category"), sort="blueprint__category__name"),
        col("assigned", _("Assigned to"), sort="sort_assigned"),
    ]


def invoice_sale_lot():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("item_blueprint", _("Item blueprint"), sort="blueprint__name"),
        col("category", _("Category"), sort="blueprint__category__name"),
        col("stock", _("In stock"), sort="stock"),
    ]


def invoice_assembly():
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("assembly_blueprint", _("Assembly blueprint"), sort="blueprint__name"),
        col("customer", _("Customer"), sort="customer__name"),
        col("assigned", _("Assigned to"), sort="sort_assigned"),
    ]


def invoice_lot(currency=""):
    return [
        _id(), _thumb(), col("name", _("Name"), sort="name"),
        col("item_blueprint", _("Item blueprint"), sort="blueprint__name"),
        col("category", _("Category"), sort="blueprint__category__name"),
        col("unit_price", _money(_("Unit price"), currency), sort="base_price"),
        col("total", _("Total"), sort="total"),
        col("stock", _("In stock"), sort="stock"),
        col("invoiced", _("In invoices"), sort="invoiced"),
    ]


def files():
    return [
        col("uploaded", _("Date & time"), sort="created_at", css="col-ts"),
        col("name", _("Name"), sort="original_name"),
        col("note", _("Note"), sort="note", blank=True),
        col("size", _("Size"), sort="size", css="col-num"),
        col("uploaded_by", _("Uploaded by"), sort="created_by__email"),
    ]


def maintenance(target=True):
    cols = [_id(), _thumb(), col("name", _("Name"), sort="name", blank=True)]
    if target:
        cols.append(col("target", _("Serviced"), sort="sort_target"))
    return cols + [
        col("maintainer", _("Maintainer"), sort="sort_maintainer"),
        col("checklist", _("Checklist"), sort="checklist", css="col-num"),
        col("completed_on", _("Completed on"), sort="completed_on", css="col-date"),
        *_created(),
        _status(),
    ]


def history(subject=True):
    cols = [col("when", _("Date & time"), sort="created_at", css="col-date")]
    if subject:
        cols.append(col("subject", _("Entity"), sort="entity_label", fixed=True))
    return cols + [
        col("action", _("Action"), sort="sort_action"),
        col("description", _("Description"), sort="message"),
        col("actor", _("By"), sort="actor_email"),
    ]


def user(forgot=True, two_factor=True):
    cols = [
        _id(), _thumb(),
        col("email", _("Email"), sort="email", css="col-email"),
        col("name", _("Full name"), sort="last_name", blank=True),
        col("role", _("Role"), sort="is_superuser", css="col-status"),
        col("created", _("Created on"), sort="created_at", css="col-date"),
        col("updated", _("Edited on"), sort="updated_at", css="col-date"),
        _status(),
        col("locked", _("Locked out"), sort="sort_locked", css="col-status"),
    ]
    if forgot:
        cols.append(col("forgot", _("Forgot password"), sort="sort_forgot", css="col-status"))
    if two_factor:
        cols.append(col("two_factor", _("2FA"), sort="sort_two_factor", css="col-status"))
    return cols


def trash():
    return [
        col("deleted", _("Deleted on"), sort="deleted", css="col-ts"),
        col("subject", _("Entity"), sort="subject", fixed=True),
        col("deleted_by", _("Deleted by"), sort="deleted_by"),
        col("how", _("Delete method"), sort="how", css="col-status"),
        col("created", _("Created on"), sort="created", css="col-ts"),
        col("created_by", _("Created by"), sort="created_by"),
    ]


# ---------------------------------------------------------------------------
# Custom fields
# ---------------------------------------------------------------------------

def from_custom(options):
    return [col(o["key"], o["label"], sort=o["key"], default=False, custom=True, group=GROUP_CUSTOM)
            for o in options]


# A comma decimal is accepted, since the app prints one.
_NUMBER = r"^\s*-?[0-9]+([.,][0-9]+)?\s*$"


# Numbers by value first, then text. The regex guard is not optional: an unguarded Cast 500s the page.
def custom_sort(key):
    # ->> (KeyTextTransform), since field_values__key yields JSONB, which orders by type first.
    text = NullIf(KeyTextTransform(key, "field_values"), Value(""), output_field=TextField())

    # output_field is mandatory on both, or Django refuses the mixed types and the page 500s.
    normalised = Func(Func(text, function="TRIM"), Value(","), Value("."),
                      function="REPLACE", output_field=TextField())
    numeric = Cast(
        Case(
            When(**{f"field_values__{key}__regex": _NUMBER}, then=normalised),
            default=None,
            output_field=TextField(),
        ),
        DecimalField(max_digits=30, decimal_places=10),
    )
    return numeric, text


# ---------------------------------------------------------------------------
# Sorting
# ---------------------------------------------------------------------------

SORT_PARAM = "sort"

DEFAULT_SORT = "-id"


def parse(raw):
    raw = (raw or "").strip()
    if raw.startswith("-"):
        return raw[1:], "desc"
    return raw, "asc"


def sortable_keys(columns):
    return {c["key"] for c in columns if c.get("sort")}


def stamp(columns, key, direction):
    for c in columns:
        if not c.get("sort"):
            continue
        c["is_sorted"] = c["key"] == key
        if not c["is_sorted"]:
            c["next"], c["ico"], c["aria"] = c["key"], "icons/lucide/sort.html", "none"
        elif direction == "asc":
            c["next"], c["ico"], c["aria"] = "-" + c["key"], "icons/lucide/sort_asc.html", "ascending"
        else:
            c["next"], c["ico"], c["aria"] = c["key"], "icons/lucide/sort_desc.html", "descending"


def order(qs, columns, key, direction):
    column = next((c for c in columns if c["key"] == key), None)
    if column is None or not column.get("sort"):
        return qs.order_by(DEFAULT_SORT)

    desc = direction == "desc"
    if column.get("custom"):
        numeric, text = custom_sort(column["sort"])
        qs = qs.annotate(_sort_num=numeric, _sort_txt=text)
        terms = [F("_sort_num"), F("_sort_txt")]
    elif column.get("blank"):
        # nulls_last cannot see an empty string. Text columns only: Postgres refuses NULLIF on an integer.
        qs = qs.annotate(_sort_txt=NullIf(F(column["sort"]), Value(""), output_field=TextField()))
        terms = [F("_sort_txt")]
    else:
        terms = [F(column["sort"])]

    ordering = [t.desc(nulls_first=True) if desc else t.asc(nulls_last=True) for t in terms]

    # A tie-break, or pagination repeats rows on one page and skips them on the next.
    if column["sort"] != "id":
        ordering.append(F("id").desc())
    return qs.order_by(*ordering)


def order_python(rows, keyfunc, direction):
    decorated = [(keyfunc(r), r) for r in rows]
    have = [(k, r) for k, r in decorated if k is not None]
    missing = [r for k, r in decorated if k is None]

    # Sorted on the key alone: model instances are not orderable, so comparing pairs raises on a tie.
    have.sort(key=lambda pair: pair[0], reverse=direction == "desc")
    ordered = [r for _k, r in have]
    return missing + ordered if direction == "desc" else ordered + missing


def text_key(value):
    return str(value or "").strip().casefold() or None
