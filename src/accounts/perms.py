# ---------------------------------------------------------------------------
# The permission grid: the one declaration of who may do what.
# One area per list page, individual and lot sharing theirs, times four rungs, plus two switches.
# Admin is is_superuser and Disabled is is_active: switches, not rungs.
# is_staff is inert: nothing reads it, so do not start.
# Every rung is global and includes the ones below, so the whole test is user.level(area) >= NEED.
# There is no per-row ownership, and a rung limits writing but never hides other users' rows.
# ---------------------------------------------------------------------------
from django.db import models
from django.utils.translation import gettext_lazy as _


# ---------------------------------------------------------------------------
# Areas and rungs
# ---------------------------------------------------------------------------

# The integers are stored: 20 is a removed rung's gap, and renumbering would change what a row means.
class Level(models.IntegerChoices):
    NONE = 0, _("None")
    VIEW = 10, _("View only")
    EDIT = 30, _("Create/Edit")
    DELETE = 40, _("Create/Edit/Delete")


# Sidebar order, which is also the order the Permissions tab draws them.
AREAS = [
    ("items", _("Items")),
    ("item_blueprints", _("Items - Blueprints")),
    ("assemblies", _("Assemblies")),
    ("assembly_blueprints", _("Assemblies - Blueprints")),
    ("invoices", _("Invoices")),
    ("maintenance", _("Maintenance")),
    ("categories", _("Categories")),
    ("partners", _("Partners")),
    ("locations", _("Locations")),
]

AREA_BY_MODEL = {
    "item": "items",
    "itemblueprint": "item_blueprints",
    "assembly": "assemblies",
    "assemblyblueprint": "assembly_blueprints",
    "invoice": "invoices",
    "invoiceline": "invoices",
    "maintenance": "maintenance",
    "category": "categories",
    "partner": "partners",
    "location": "locations",
}

# Spelled out, not built by f-string, so a grep for the column finds it.
FIELD = {
    "items": "perm_items",
    "item_blueprints": "perm_item_blueprints",
    "assemblies": "perm_assemblies",
    "assembly_blueprints": "perm_assembly_blueprints",
    "invoices": "perm_invoices",
    "maintenance": "perm_maintenance",
    "categories": "perm_categories",
    "partners": "perm_partners",
    "locations": "perm_locations",
}


def area_for(obj):
    return AREA_BY_MODEL.get(getattr(getattr(obj, "_meta", None), "model_name", obj))


# ---------------------------------------------------------------------------
# Refusing
# ---------------------------------------------------------------------------

WHY_VIEW = _("No access")
WHY_EDIT = _("No permission to edit")
WHY_DELETE = _("No permission to delete")


def why(need):
    return {Level.DELETE: WHY_DELETE, Level.EDIT: WHY_EDIT}.get(need, WHY_VIEW)


# A refused page gets the No access page; a refused action, or anything htmx asked for, gets a toast.
def refuse(request, need=None):
    from django.shortcuts import redirect, render
    from django.urls import reverse

    from core.http import api_errors, is_api, referer
    from core.toasts import fail

    if is_api(request):
        return api_errors([(None, why(need))], 403)
    phone = (getattr(request.resolver_match, "url_name", "") or "").startswith("phone_")
    htmx = getattr(request, "htmx", False)
    back = referer(request) or reverse("phone_home" if phone else "home")
    if request.method in ("GET", "HEAD", "OPTIONS") and not htmx:
        return render(request, "phone/access_denied.html" if phone else "access_denied.html",
                      {"section": _("No access"), "section_icon": "icons/lucide/lock.html", "back_url": back,
                       "nav_section": _nav_section(request)},
                      status=403)
    fail(request, why(need))
    if not htmx:
        return redirect(back)

    # Not a 403: htmx swaps nothing from a 4xx, and the toast arrives as an out-of-band swap.
    resp = render(request, "_toasts_oob.html")
    resp["HX-Reswap"] = "none"
    return resp


# The sidebar tells every other section apart by route name, but Items spans several route families.
def _nav_section(request):
    name = getattr(request.resolver_match, "url_name", "") or ""
    return "items" if name.startswith(("individual_", "lot_", "order_list")) else ""


# login_required goes OUTSIDE this, so a stranger gets the login page, not a 403 confirming the page.
def require(area=None, need=None, admin=False):
    def deco(view):
        def wrapped(request, *args, **kwargs):
            user = request.user
            if admin and not (user.is_active and user.is_superuser):
                return refuse(request)
            if area is not None and user.level(area) < (need or Level.VIEW):
                return refuse(request, need or Level.VIEW)
            return view(request, *args, **kwargs)
        wrapped.__name__ = getattr(view, "__name__", "wrapped")
        wrapped.__doc__ = view.__doc__
        return wrapped
    return deco


# ---------------------------------------------------------------------------
# Route rules
# ---------------------------------------------------------------------------

ADMIN = "admin"
DENY = "deny"

# Security: the only routes that pass with no rule; any other route without one is refused.
OPEN_ROUTES = {
    "login", "logout", "password_forgot", "password_set", "profile", "open_on_phone",
    "login_code", "two_factor_on", "two_factor_off", "token_create", "token_edit", "token_delete",
    "phone_login", "phone_login_code", "phone_qr_login", "phone_home",
    "setup_welcome", "setup_admin", "setup_general", "setup_security", "setup_backups", "setup_cleanup",
    "setup_email", "setup_finish",
    "home", "overview_version", "overview_update", "media", "label_print_preview", "health",
    "robots", "api",
}

LABEL_ROUTES = ("label_print_form", "label_pdf")

# A tab listing another area's rows needs that area as well as its own.
TAB_AREAS = {"assembly_maintenance": "maintenance", "item_maintenance": "maintenance"}

# These create items, so they need the Items area as well as their own.
CREATES_ITEMS = {"invoice_create_items", "assembly_create_missing", "api_invoice_create_items"}

METHOD_LEVEL = {"GET": Level.VIEW, "HEAD": Level.VIEW, "OPTIONS": Level.VIEW,
                "POST": Level.EDIT, "PUT": Level.EDIT, "PATCH": Level.EDIT, "DELETE": Level.DELETE}

# POSTs that only read.
READ_POSTS = {"assembly_blueprint_costing", "label_pdf"}


def level_needed(name, method):
    if method not in ("POST", "PUT", "PATCH", "DELETE") or name in READ_POSTS:
        return Level.VIEW
    if name.endswith("_delete"):
        return Level.DELETE

    # The API's DELETE of a tab's row or a thumbnail is what the page does under Create/Edit.
    if method == "DELETE" and name.endswith(("_row", "_thumbnail")):
        return Level.EDIT
    return METHOD_LEVEL.get(method, Level.EDIT)


# First match wins, so a longer prefix goes first.
ROUTE_PREFIXES = [
    ("system_settings", ADMIN),
    ("email_", ADMIN),
    ("backup", ADMIN),
    ("label_design", ADMIN),
    ("label_preview", ADMIN),
    ("activity_feed", ADMIN),
    ("api_history", ADMIN),
    ("user_", ADMIN),
    ("trash_", ADMIN),
    ("individual_item_", ("items",)),
    ("individual_blueprint_", ("item_blueprints",)),
    ("lot_item_", ("items",)),
    ("lot_blueprint_", ("item_blueprints",)),
    ("item_blueprint_", ("item_blueprints",)),
    ("item_", ("items",)),
    ("assembly_blueprint_", ("assembly_blueprints",)),
    ("assembly_order_list", ("item_blueprints",)),
    ("assembly_", ("assemblies",)),
    ("phone_assembly", ("assemblies",)),
    ("phone_assign", ("assemblies",)),
    ("phone_item", ("items",)),
    ("invoice_", ("invoices",)),
    ("phone_invoice", ("invoices",)),
    ("order_list", ("item_blueprints",)),
    ("maintenance_", ("maintenance",)),
    ("category_", ("categories",)),
    ("partner_", ("partners",)),
    ("location_", ("locations",)),
]

def _selected_items(params):
    from inventory.models import ItemPlacement

    ids, piles = set(), set()
    for kind, _sep, sid in (t.partition(":") for t in params.getlist("sel")):
        if sid.isdigit() and kind == "item":
            ids.add(int(sid))
        elif sid.isdigit() and kind == "placement":
            piles.add(int(sid))
    if piles:
        ids |= set(ItemPlacement.objects.filter(pk__in=piles).values_list("item_id", flat=True))
    return ids


def _label_rules(params):
    rules = [("items",)] if _selected_items(params) else []
    if any(t.startswith("assembly:") for t in params.getlist("sel")):
        rules.append(("assemblies",))
    return rules


def _model_rules(model):
    if model in ("user", "systemsettings"):
        return ADMIN
    area = AREA_BY_MODEL.get(model)
    return [(area,)] if area else DENY


# None, ADMIN, DENY, or rules that must all hold, each a tuple of areas any one of which will do.
def route_rules(request, kwargs):
    params = request.POST if request.method == "POST" else request.GET
    model = kwargs.get("model") or kwargs.get("etype") or kwargs.get("entity")
    name = request.resolver_match.url_name or ""

    # Restoring is an admin's, whichever list the record is in.
    if name.endswith("_restore"):
        return ADMIN
    if model:
        rules = _model_rules(model)
        if name in CREATES_ITEMS and isinstance(rules, list):
            rules = rules + [("items",)]
        if name in TAB_AREAS and isinstance(rules, list):
            rules = rules + [(TAB_AREAS[name],)]
        return rules
    if name in LABEL_ROUTES:
        return _label_rules(params)
    for prefix, target in ROUTE_PREFIXES:
        if name.startswith(prefix):
            if target == ADMIN:
                return ADMIN
            return [target, ("items",)] if name in CREATES_ITEMS else [target]
    return None if name in OPEN_ROUTES else DENY


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------

# The one server-side check behind every greyed control. A stranger passes through to login_required.
class AreaGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        match = request.resolver_match
        if user is None or not user.is_authenticated or match is None:
            return None
        rules = route_rules(request, view_kwargs)
        if rules is None:
            return None
        if rules == DENY:
            return refuse(request)
        if rules == ADMIN:
            if user.is_active and user.is_superuser:
                return None
            return refuse(request)
        need = level_needed(match.url_name or "", request.method)
        if allowed(user, rules, need):
            return None
        return refuse(request, need)


def allowed(user, rules, need):
    if rules is None:
        return True
    if rules == DENY:
        return False
    if rules == ADMIN:
        return user.is_active and user.is_superuser
    return all(any(user.level(area) >= need for area in rule) for rule in rules)


# The tooltip of a control greyed out by permission: the rung it needs, and where.
def needs(level, area):
    return _("Needs %(level)s permission on %(area)s") % {"level": Level(level).label, "area": dict(AREAS)[area]}


def why_not(user, rules, need):
    if allowed(user, rules, need):
        return ""
    for rule in rules if isinstance(rules, list) else ():
        if not any(user.level(area) >= need for area in rule):
            return needs(need, rule[0])
    return why(need)


def _can(user, rules):
    return {"edit": allowed(user, rules, Level.EDIT), "delete": allowed(user, rules, Level.DELETE),
            "edit_why": why_not(user, rules, Level.EDIT), "delete_why": why_not(user, rules, Level.DELETE)}


def _page_can(request):
    user, match = request.user, request.resolver_match
    rules = route_rules(request, match.kwargs) if match and user.is_authenticated else None
    return _can(user, rules)


# For a page whose controls post to another area than its own route.
def area_can(user, area):
    return _can(user, [(area,)])


# What the current route lets this user do, so a control greys exactly where the gate above would refuse.
# Lazy: error pages render through every processor, and this one reads the database.
def page_access(request):
    from django.utils.functional import SimpleLazyObject

    return {"can": SimpleLazyObject(lambda: _page_can(request))}
