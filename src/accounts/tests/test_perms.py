# ---------------------------------------------------------------------------
# The permission gate, walked over every route in the URLconf, so a new route is covered without a new test.
# The area a route needs is read off its path here, apart from perms.ROUTE_PREFIXES, so the two must agree.
# A stranger is sent to sign-in and a user without the rung is refused, before any view runs.
# ---------------------------------------------------------------------------
import re
import tempfile
from functools import cache
from unittest import mock
from urllib.parse import urlsplit

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.http import HttpResponse
from django.test import RequestFactory, TestCase, override_settings
from django.urls import URLResolver, get_resolver, resolve, reverse
from django.urls.converters import IntConverter, PathConverter

from accounts import perms
from accounts.models import User
from accounts.perms import Level
from core import media
from core.models import SystemSettings
from inventory import api, views
from inventory.models import Category

ADMIN, OPEN, LABELS = "admin", "open", "labels"
AREAS = [area for area, _label in perms.AREAS]
ENTITY_PATH = {model: path for path, model, _name in views.ENTITY_PAGES}

# The only routes a signed-in user passes with no rung at all.
OPEN_ROUTES = {
    "login", "login_code", "logout", "password_forgot", "password_set", "profile", "two_factor_on",
    "two_factor_off", "token_create", "token_edit", "token_delete", "open_on_phone",
    "phone_login", "phone_login_code", "phone_qr_login", "phone_home", "home",
    "overview_version", "overview_update", "media", "label_print_preview", "health", "robots",
    "setup_welcome", "setup_admin", "setup_general", "setup_security", "setup_backups", "setup_cleanup",
    "setup_email", "setup_finish", "api",
}

# Of those, the ones a stranger may open.
PUBLIC_ROUTES = OPEN_ROUTES - {"profile", "two_factor_on", "two_factor_off", "token_create", "token_edit",
                               "token_delete", "open_on_phone", "phone_home", "home", "overview_version", "overview_update", "media",
                               "label_print_preview", "api"}

SETUP_ROUTES = sorted(name for name in OPEN_ROUTES if name.startswith("setup_"))

# First match wins, so a longer path goes first.
AREA_BY_PATH = [
    ("/system-settings/", ADMIN),
    ("/label-design/", ADMIN),
    ("/inventory/history/", ADMIN),
    ("/inventory/users/", ADMIN),
    ("/inventory/trash/", ADMIN),
    ("/inventory/assemblies/order-list/", "item_blueprints"),
    ("/inventory/order-list/", "item_blueprints"),
    ("/inventory/items/", "items"),
    ("/inventory/item-blueprints/", "item_blueprints"),
    ("/inventory/assemblies/", "assemblies"),
    ("/inventory/assembly-blueprints/", "assembly_blueprints"),
    ("/inventory/invoices/", "invoices"),
    ("/inventory/maintenance/", "maintenance"),
    ("/inventory/categories/", "categories"),
    ("/inventory/partners/", "partners"),
    ("/inventory/locations/", "locations"),
    *[(f"/api/v1/{path}/", perms.AREA_BY_MODEL.get(model)) for path, model, _name in api.LISTS],
    ("/api/v1/order-list/", "item_blueprints"),
    ("/api/v1/history/", ADMIN),
    ("/m/items/", "items"),
    ("/m/assemblies/", "assemblies"),
    ("/m/invoices/", "invoices"),
]

# A tab listing another area's rows, or a button creating items, needs that area too.
ALSO_NEEDS = {
    "inventory:item_maintenance": "maintenance",
    "inventory:assembly_maintenance": "maintenance",
    "inventory:invoice_create_items": "items",
    "inventory:assembly_create_missing": "items",
    "api_invoice_create_items": "items",
}

READ_POSTS = {"inventory:assembly_blueprint_costing", "label_pdf"}

REFUSED = HttpResponse("refused", status=403)
GATE = perms.AreaGateMiddleware(lambda request: None)


def _walk(patterns, namespace=""):
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from _walk(p.url_patterns, namespace + (p.namespace + ":" if p.namespace else ""))
        elif p.name:
            yield namespace + p.name, p


# One URL per route; a route naming an entity type gets one per type.
@cache
def _routes():
    found = []
    for name, p in _walk(get_resolver().url_patterns):
        variants = [{}]
        for key, converter in p.pattern.converters.items():
            if key in ("etype", "entity"):
                values = list(ENTITY_PATH)
            elif isinstance(converter, IntConverter):
                values = [1]
            elif isinstance(converter, PathConverter):
                values = ["images/x.webp"]
            else:
                values = ["x"]
            variants = [dict(v, **{key: value}) for v in variants for value in values]
        found += [(name, reverse(name, kwargs=v or None)) for v in variants]
    return found


def _expected(name, url):
    if name in OPEN_ROUTES:
        return OPEN
    if name in ("label_print_form", "label_pdf"):
        return LABELS
    path = urlsplit(url).path
    if name.startswith("api_") and name.endswith("_restore"):
        return ADMIN
    entity = re.match(r"/inventory/(?:history|custom-fields)/(\w+)/", path)
    if entity:
        path = f"/inventory/{ENTITY_PATH[entity.group(1)]}/"
    return next((area for prefix, area in AREA_BY_PATH if path.startswith(prefix)), None)


def _need(name, method):
    if method == "GET" or name in READ_POSTS:
        return Level.VIEW
    return Level.DELETE if name.endswith("_delete") else Level.EDIT


def _user(superuser=False, **levels):
    return User(email="someone@example.com", is_active=True, is_superuser=superuser,
                **{perms.FIELD[area]: level for area, level in levels.items()})


def _saved(email, **levels):
    user = _user(**levels)
    user.email = email
    user.save()
    return user


def _passes(user, method, url, data=None):
    factory = RequestFactory()
    request = factory.get(url, data) if method == "GET" else factory.post(url, data or {})
    # Read by the upload handler when the body is parsed.
    request.session = {}
    request.user = user
    request.resolver_match = match = resolve(request.path_info)
    return GATE.process_view(request, match.func, match.args, match.kwargs) is None


@mock.patch.object(perms, "refuse", return_value=REFUSED)
class GateTests(TestCase):
    def test_every_route_is_classified(self, _refuse):
        self.assertEqual([f"{name} {url}" for name, url in _routes() if _expected(name, url) is None], [])

    def test_admin_passes_every_route(self, _refuse):
        admin = _user(superuser=True)
        refused = [f"{method} {url}" for _name, url in _routes() for method in ("GET", "POST")
                   if not _passes(admin, method, url)]
        self.assertEqual(refused, [])

    def test_without_a_rung_only_open_routes_pass(self, _refuse):
        nobody = _user()
        wrong = [f"{method} {url}" for name, url in _routes() if _expected(name, url) != LABELS
                 for method in ("GET", "POST") if _passes(nobody, method, url) != (_expected(name, url) == OPEN)]
        self.assertEqual(wrong, [])

    def test_admin_routes_refuse_every_rung(self, _refuse):
        everything = _user(**{area: Level.DELETE for area in AREAS})
        passed = [f"{method} {url}" for name, url in _routes() if _expected(name, url) == ADMIN
                  for method in ("GET", "POST") if _passes(everything, method, url)]
        self.assertEqual(passed, [])

    def test_each_route_needs_its_rung_on_its_own_area(self, _refuse):
        wrong = []
        for name, url in _routes():
            area, extra = _expected(name, url), ALSO_NEEDS.get(name)
            if area in (ADMIN, OPEN, LABELS):
                continue
            for method in ("GET", "POST"):
                need = _need(name, method)
                for level in (Level.VIEW, Level.EDIT, Level.DELETE):
                    user = _user(**{area: level, **({extra: Level.DELETE} if extra else {})})
                    if _passes(user, method, url) != (level >= need):
                        wrong.append(f"{method} {url} with {level.label} on {area}")
                if _passes(_user(**{a: Level.DELETE for a in AREAS if a != area}), method, url):
                    wrong.append(f"{method} {url} without {area}")
                if extra and _passes(_user(**{a: Level.DELETE for a in AREAS if a != extra}), method, url):
                    wrong.append(f"{method} {url} without {extra}")
        self.assertEqual(wrong, [])

    def test_labels_need_the_area_of_every_row_printed(self, _refuse):
        items, assemblies = _user(items=Level.VIEW), _user(assemblies=Level.VIEW)
        both = _user(items=Level.VIEW, assemblies=Level.VIEW)
        for method, url in (("GET", reverse("label_print_form")), ("POST", reverse("label_pdf"))):
            with self.subTest(url=url):
                self.assertTrue(_passes(_user(), method, url, {}))
                self.assertTrue(_passes(items, method, url, {"sel": ["item:1"]}))
                self.assertFalse(_passes(assemblies, method, url, {"sel": ["item:1"]}))
                self.assertTrue(_passes(assemblies, method, url, {"sel": ["assembly:1"]}))
                self.assertFalse(_passes(items, method, url, {"sel": ["item:1", "assembly:1"]}))
                self.assertTrue(_passes(both, method, url, {"sel": ["item:1", "assembly:1"]}))


class RefusalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name="Parts")
        cls.nobody = _saved("nobody@example.com")
        cls.viewer = _saved("viewer@example.com", categories=Level.VIEW)
        cls.editor = _saved("editor@example.com", categories=Level.EDIT)
        cls.deleter = _saved("deleter@example.com", categories=Level.DELETE)
        cls.everything = _saved("everything@example.com", **{area: Level.DELETE for area in AREAS})

    def test_a_refused_page_is_a_403(self):
        self.client.force_login(self.nobody)
        resp = self.client.get(reverse("inventory:category_list"))
        self.assertEqual(resp.status_code, 403)
        self.assertTemplateUsed(resp, "access_denied.html")
        resp = self.client.get(reverse("phone_item_list"))
        self.assertEqual(resp.status_code, 403)
        self.assertTemplateUsed(resp, "phone/access_denied.html")

    def test_view_only_cannot_edit(self):
        url = reverse("inventory:category_edit", args=[self.category.pk])
        self.client.force_login(self.viewer)
        self.client.post(url, {"name": "Renamed", "note": ""})
        resp = self.client.post(url, {"name": "Renamed", "note": ""}, headers={"HX-Request": "true"})
        self.assertEqual(resp["HX-Reswap"], "none")
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, "Parts")

        self.client.force_login(self.editor)
        self.client.post(url, {"name": "Renamed", "note": ""})
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, "Renamed")

    def test_create_edit_cannot_delete(self):
        url = reverse("inventory:category_delete", args=[self.category.pk])
        self.client.force_login(self.editor)
        self.client.post(url)
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())

        self.client.force_login(self.deleter)
        self.client.post(url)
        self.assertFalse(Category.objects.filter(pk=self.category.pk).exists())

    def test_every_rung_is_still_not_admin(self):
        self.client.force_login(self.everything)
        for name in ("system_settings", "backups", "label_design", "inventory:user_list", "inventory:trash_list",
                     "inventory:activity_feed"):
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 403)

    def test_a_disabled_account_is_signed_out(self):
        self.client.force_login(self.viewer)
        url = reverse("inventory:category_list")
        self.assertEqual(self.client.get(url).status_code, 200)
        User.objects.filter(pk=self.viewer.pk).update(is_active=False)
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(urlsplit(resp["Location"]).path, reverse("login"))


class StrangerTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")

    def test_every_route_sends_a_stranger_to_sign_in(self):
        sign_in = {reverse("login"), reverse("phone_login")}
        leaks = []
        for name, url in _routes():
            if name in PUBLIC_ROUTES or url.startswith("/api/"):
                continue
            answers = {}
            for method in ("get", "post"):
                resp = getattr(self.client, method)(url)
                answers[method] = (resp.status_code, urlsplit(resp.get("Location", "")).path)
            to_sign_in = [m for m, (code, to) in answers.items() if code == 302 and to in sign_in]
            other = [m for m, (code, to) in answers.items() if code != 405 and m not in to_sign_in]
            if other or not to_sign_in:
                leaks.append(f"{url} {answers}")
        self.assertEqual(leaks, [])

    # Nor does a browser's session count there: only a token does.
    def test_every_api_route_refuses_without_a_token(self):
        SystemSettings.objects.update_or_create(pk=1, defaults={"api_enabled": True})
        self.client.force_login(User.objects.get())
        leaks = []
        for name, url in _routes():
            if not url.startswith("/api/"):
                continue
            for method in ("get", "post", "put", "patch", "delete"):
                resp = getattr(self.client, method)(url)
                if resp.status_code != 401 or resp["WWW-Authenticate"] != "Bearer":
                    leaks.append(f"{method} {url} {resp.status_code}")
        self.assertEqual(leaks, [])

    @override_settings(SETUP_TOKEN="t" * 16)
    def test_setup_is_closed_once_an_account_exists(self):
        for name in SETUP_ROUTES:
            with self.subTest(name=name):
                self.assertEqual(self.client.get(reverse(name)).status_code, 404)
                self.assertEqual(self.client.post(reverse(name), {"token": "t" * 16}).status_code, 404)
        self.assertEqual(User.objects.count(), 1)


class MediaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = _saved("alice@example.com")
        cls.bob = _saved("bob@example.com")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        storages = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                                                     "OPTIONS": {"location": tmp.name}}}
        overridden = override_settings(STORAGES=storages)
        overridden.enable()
        self.addCleanup(overridden.disable)

    def _signed_for(self, user, name):
        with mock.patch("core.media.get_current_user", return_value=user):
            return media.url(name)

    def _get(self, url):
        resp = self.client.get(url)
        body = b"".join(resp.streaming_content) if resp.streaming else resp.content
        return resp.status_code, body

    def test_a_picture_opens_only_for_the_user_it_was_signed_for(self):
        name = default_storage.save("images/a.webp", ContentFile(b"picture"))
        url = self._signed_for(self.alice, name)
        self.client.force_login(self.alice)
        self.assertEqual(self._get(url), (200, b"picture"))
        self.assertEqual(self._get(url.split("?")[0])[0], 404)
        self.assertEqual(self._get(url[:-1] + ("1" if url.endswith("0") else "0"))[0], 404)

        self.client.force_login(self.bob)
        self.assertEqual(self._get(url)[0], 404)

    def test_only_pictures_are_served_by_signature(self):
        name = default_storage.save("files/a.pdf", ContentFile(b"document"))
        self.client.force_login(self.alice)
        self.assertEqual(self._get(self._signed_for(self.alice, name))[0], 404)
