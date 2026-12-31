# ---------------------------------------------------------------------------
# The API: the token that opens it, the permission grid behind it, and every address of every list.
# Rules the pages own are tested with them; here it is that an address reaches them and says what they refuse.
# ---------------------------------------------------------------------------
import datetime
import io
import json
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.http import HttpResponse
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from accounts.models import ApiToken, User
from accounts.perms import Level
from core.activity import render_activity
from core.models import ActivityLog, Attachment, FieldSchema, GalleryImage, SystemSettings
from inventory import api
from inventory.models import (Assembly, BlueprintSupplier, Category, Invoice, Item, ItemBlueprint, Maintenance,
                              PriceTier)

from .test_import import SERIAL, ImportTestCase, LocalMediaMixin


def _token(user, **fields):
    return ApiToken(user=user, name="Agent", **fields).issue()


def _png():
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "red").save(buf, "PNG")
    return buf.getvalue()


class ApiTestCase(ImportTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        SystemSettings.objects.filter(pk=1).update(api_enabled=True)
        cls.token = _token(cls.admin)

    # No session: ImportTestCase signs one in, and the API must not need it.
    def setUp(self):
        self.client.logout()

    def _call(self, method, path, data=None, token=None, status=200, **extra):
        if data is not None and "content_type" not in extra and method != "GET":
            data, extra = json.dumps(data), {"content_type": "application/json"}
        resp = getattr(self.client, method.lower())(
            f"/api/v1/{path}", data, headers={"Authorization": f"Bearer {token or self.token}"}, **extra)
        body = resp.json() if resp.get("Content-Type") == "application/json" else None
        self.assertEqual(resp.status_code, status, body)
        return body

    def _refused(self, method, path, data=None, status=400, **extra):
        found = self._call(method, path, data, status=status, **extra)["errors"]
        return [(e["field"], e["message"]) for e in found]


class TokenTests(ApiTestCase):
    def _status(self, header):
        return self.client.get("/api/v1/", headers={"Authorization": header} if header else {}).status_code

    def test_only_a_live_token_of_a_live_account_opens_it(self):
        self.assertEqual(self._status(f"Bearer {self.token}"), 200)
        self.assertEqual(self._status(f"bearer {self.token}"), 200)
        for header in ("", "Bearer", "Bearer nonsense", f"Token {self.token}", f"Bearer {self.token}x"):
            with self.subTest(header=header):
                self.assertEqual(self._status(header), 401)

        today = timezone.localdate()
        self.assertEqual(self._status("Bearer " + _token(self.admin, expires_on=today)), 200)
        self.assertEqual(self._status("Bearer " + _token(
            self.admin, expires_on=today - datetime.timedelta(days=1))), 401)

        # Security: it opens the API only, never a page.
        page = self.client.get(reverse("inventory:category_list"), headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual((page.status_code, page["Location"].split("?")[0]), (302, reverse("login")))

        User.objects.filter(pk=self.admin.pk).update(is_active=False)
        self.assertEqual(self._status(f"Bearer {self.token}"), 401)

    def test_switched_off_it_refuses_every_token(self):
        self.assertFalse(SystemSettings().api_enabled)
        SystemSettings.objects.filter(pk=1).update(api_enabled=False)
        self.assertEqual(self._status(f"Bearer {self.token}"), 403)

    def test_the_token_itself_is_never_stored(self):
        row = ApiToken.objects.get()
        self.assertNotIn(self.token, [str(v) for v in vars(row).values()])

    def test_no_cookie_is_set(self):
        resp = self.client.post("/api/v1/categories/", json.dumps({"name": "Nuts"}), content_type="application/json",
                                headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual((resp.status_code, dict(resp.cookies)), (201, {}))


class TokenPageTests(ImportTestCase):
    def setUp(self):
        self.client.force_login(self.alice)
        SystemSettings.objects.filter(pk=1).update(api_enabled=True)

    def _history(self):
        return [render_activity(row) for row in ActivityLog.objects.filter(message__startswith="api_token").order_by("id")]

    def _create(self, **data):
        return self.client.post(reverse("token_create"), data, headers={"HX-Request": "true"})

    def test_a_user_creates_and_deletes_their_own(self):
        self.assertContains(self.client.get(reverse("profile")), "Create API token")
        self.assertContains(self.client.get(reverse("token_create")), "Same as my account")
        resp = self._create(name="Stock agent", expires_on="")
        token = resp.context["token"]
        self.assertTrue(token.startswith("jt_"))
        self.assertContains(resp, token)
        self.assertContains(resp, '<div class="token-name">Stock agent<span><span class="state-pill state-active">Enabled</span></span></div>')
        self.assertEqual(ApiToken.user_for(token), self.alice)
        page = self.client.get(reverse("profile"))
        self.assertContains(page, "Stock agent")
        self.assertNotContains(page, token)

        row = self.alice.api_tokens.get()
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(reverse("token_delete", args=[row.pk])).status_code, 404)
        self.client.force_login(self.alice)
        self.assertRedirects(self.client.post(reverse("token_delete", args=[row.pk])), reverse("profile") + "?tab=tokens")
        self.assertIsNone(ApiToken.user_for(token))
        self.assertEqual(self._history(), ["Created the API token Stock agent.", "Deleted the API token Stock agent."])

    def test_a_wrong_form_creates_none(self):
        past = (timezone.localdate() - datetime.timedelta(days=1)).isoformat()
        self.assertContains(self._create(name="", expires_on=past), "Pick today or a later day.")
        self.assertFalse(ApiToken.objects.exists())

    def _edit(self, row, **data):
        return self.client.post(reverse("token_edit", args=[row.pk]), data, headers={"HX-Request": "true"})

    def test_a_user_edits_their_own(self):
        User.objects.filter(pk=self.alice.pk).update(perm_items=Level.DELETE, perm_partners=Level.VIEW)
        past = timezone.localdate() - datetime.timedelta(days=1)
        token = _token(self.alice, expires_on=past)
        row = self.alice.api_tokens.get()
        self.assertIsNone(ApiToken.user_for(token))
        self.assertContains(self.client.get(reverse("profile")), '<span class="state-pill state-overdue">Expired</span>')

        # A day already past may stay, but not be picked.
        self.assertEqual(self._edit(row, name="Renamed", expires_on=past.isoformat(), enabled="on", perm_items=Level.VIEW,
                                    perm_partners=Level.NONE).status_code, 204)
        row.refresh_from_db()
        self.assertEqual((row.name, row.expires_on, row.permissions), ("Renamed", past, {"items": 10, "partners": 0}))
        self.assertContains(self._edit(row, name="Renamed", expires_on="2020-01-01"), "Pick today or a later day.")

        self._edit(row, name="Renamed", expires_on="", enabled="on", perm_items=Level.VIEW)
        user = ApiToken.user_for(token)
        self.assertEqual((user, user.level("items"), user.level("partners")), (self.alice, Level.VIEW, Level.VIEW))
        self._edit(row, name="Renamed", expires_on="", enabled="on", perm_items=Level.VIEW)
        self.assertEqual(self._history(), ["Edited the API token Renamed."] * 2)

        self.client.force_login(self.admin)
        self.assertEqual(self._edit(row, name="Taken").status_code, 404)

    def test_a_disabled_token_works_again_once_enabled(self):
        self.assertNotIn("enabled", self.client.get(reverse("token_create")).context["form"].fields)
        token = _token(self.alice)
        row = self.alice.api_tokens.get()
        self._edit(row, name="Agent", expires_on="")
        self.assertIsNone(ApiToken.user_for(token))
        self.assertContains(self.client.get(reverse("profile")), '<span class="state-pill state-disabled">Disabled</span>')
        self._edit(row, name="Renamed", expires_on="", enabled="on")
        self.assertEqual(ApiToken.user_for(token), self.alice)
        self.assertEqual(self._history(), ["Disabled the API token Agent.", "Enabled the API token Renamed.",
                                           "Edited the API token Renamed."])

    def test_no_permission_above_the_users_own_is_offered(self):
        User.objects.filter(pk=self.alice.pk).update(perm_items=Level.EDIT)
        form = self.client.get(reverse("token_create")).context["form"]
        self.assertEqual([value for value, _label in form.fields["perm_items"].choices], ["", 0, 10, 30])
        self.assertEqual([value for value, _label in form.fields["perm_partners"].choices], ["", 0])
        self.assertIn("perm_items", self._create(name="Agent", perm_items=Level.DELETE).context["form"].errors)
        self.assertFalse(ApiToken.objects.exists())

        # Set while the user could do more: the popup shows what it comes to now.
        _token(self.alice, permissions={"items": Level.DELETE})
        form = self.client.get(reverse("token_edit", args=[self.alice.api_tokens.get().pk])).context["form"]
        self.assertEqual(form["perm_items"].value(), Level.EDIT)

    def test_an_admin_switches_it_on_in_system_settings(self):
        SystemSettings.objects.filter(pk=1).update(api_enabled=False)
        self.client.force_login(self.admin)
        before = SystemSettings.objects.values().get(pk=1)
        form = self.client.get(reverse("system_settings")).context["form"]
        data = {name: form[name].value() for name in form.fields}
        data = {name: value for name, value in data.items() if value not in (None, "", False)}
        self.assertEqual(self.client.post(reverse("system_settings"), {**data, "api_enabled": "on"}).status_code, 302)
        after = SystemSettings.objects.values().get(pk=1)

        # A first save writes the alert levels out, each at its default.
        self.assertEqual({name for name in after if after[name] != before[name]} - {"updated_at", "overview_levels"},
                         {"api_enabled"})
        self.client.post(reverse("system_settings"), data)
        self.assertFalse(SystemSettings.objects.get(pk=1).api_enabled)

    def test_switched_off_there_is_nothing_to_create(self):
        SystemSettings.objects.filter(pk=1).update(api_enabled=False)
        page = self.client.get(reverse("profile") + "?tab=tokens")
        self.assertNotContains(page, "Create API token")
        self.assertEqual(page.context["open_tab"], "general")
        self._create(name="Agent")
        self.assertFalse(ApiToken.objects.exists())

    def test_disabling_an_account_ends_its_tokens(self):
        _token(self.alice)
        self.client.force_login(self.admin)
        self.client.post(reverse("inventory:user_actions", args=[self.alice.pk]), {"disabled": "on"})
        self.assertFalse(self.alice.api_tokens.exists())


class PermissionTests(ApiTestCase):
    def _as(self, **levels):
        User.objects.filter(pk=self.alice.pk).update(**{f"perm_{area}": level for area, level in levels.items()})
        return _token(self.alice)

    def test_a_token_does_what_its_user_may(self):
        token = self._as(categories=Level.VIEW)
        path = f"categories/{self.category.pk}/"
        self._call("GET", path, token=token)
        self._call("PATCH", path, {"note": "x"}, token=token, status=403)
        self._call("GET", "items/", token=token, status=403)

        token = self._as(categories=Level.EDIT)
        self._call("PATCH", path, {"note": "x"}, token=token)
        self._call("DELETE", path, token=token, status=403)
        self._call("POST", path + "restore/", token=token, status=403)
        self._call("GET", "categories/?deleted=true", token=token, status=403)

    def test_a_token_may_be_allowed_less_than_its_user_never_more(self):
        self._as(items=Level.VIEW, categories=Level.DELETE, partners=Level.EDIT)
        token = _token(self.alice, permissions={"items": Level.DELETE, "categories": Level.VIEW, "partners": Level.NONE})
        path = f"categories/{self.category.pk}/"
        self._call("GET", path, token=token)
        self._call("PATCH", path, {"note": "x"}, token=token, status=403)
        self._call("GET", "partners/", token=token, status=403)
        self._call("DELETE", f"items/{self.sensor_a.pk}/", token=token, status=403)
        found = self._call("GET", "", token=token)["lists"]
        self.assertEqual({p: told["permission"] for p, told in found.items()}, {"items": "view", "categories": "view"})

    def test_an_admins_token_may_be_limited_too(self):
        token = _token(self.admin, permissions={"categories": Level.EDIT, "items": Level.VIEW})
        path = f"categories/{Category.objects.create(name='Unused').pk}/"
        self._call("PATCH", path, {"note": "x"}, token=token)
        self._call("DELETE", path, token=token, status=403)
        self._call("DELETE", path, status=204)
        self._call("POST", path + "restore/", token=token, status=403)
        self._call("POST", path + "restore/")

        kit = f"assemblies/{self.kit_1.pk}/"
        self._call("DELETE", kit + "?contents=true", token=token, status=403)
        self._call("DELETE", kit + "?contents=true", status=204)
        self._call("POST", kit + "restore/?contents=true", token=token, status=403)
        self._call("POST", kit + "restore/", token=token)

    def test_a_tabs_row_goes_under_create_edit(self):
        token = self._as(assembly_blueprints=Level.EDIT)
        row = self.kit.materials.first()
        self._call("DELETE", f"assembly-blueprints/{self.kit.pk}/blueprints/{row.pk}/", token=token, status=204)

    def test_creating_items_takes_items(self):
        token = self._as(assemblies=Level.EDIT, invoices=Level.EDIT)
        self._call("POST", f"invoices/{self.invoice.pk}/create-items/", token=token, status=403)
        data = {"item_blueprint_name": "Sensor", "quantity": 1}
        self._call("POST", f"assemblies/{self.kit_1.pk}/missing/", data, token=token, status=400)
        self.assertEqual(self.kit_1.items.count(), 0)

    def test_deleting_contents_takes_items(self):
        token = self._as(assemblies=Level.DELETE)
        self._call("DELETE", f"assemblies/{self.kit_1.pk}/?contents=true", token=token, status=403)
        self._call("DELETE", f"assemblies/{self.kit_1.pk}/", token=token, status=204)

    # A page may refuse with an answer alone, which must not read as done.
    def test_a_page_that_refuses_without_a_word_is_a_refusal_here(self):
        with mock.patch.dict(api._DELETES, {"category": lambda request, pk: HttpResponse(status=403)}):
            self._call("DELETE", f"categories/{self.category.pk}/", status=403)

    def test_the_index_tells_what_the_user_may_open(self):
        found = self._call("GET", "", token=self._as(items=Level.VIEW, partners=Level.DELETE))
        self.assertEqual({path: told["permission"] for path, told in found["lists"].items()},
                         {"items": "view", "partners": "delete"})
        self.assertEqual(found["user"], "alice@example.com")


class RequestTests(ApiTestCase):
    def test_what_is_not_an_object_is_refused(self):
        for body in ("", "{", "[]", '"x"', "\x00"):
            with self.subTest(body=body):
                self._call("POST", "categories/", body, status=400, content_type="application/json")
        self._call("POST", "categories/", {"name": "Nuts", "file": SimpleUploadedFile("a.txt", b"x")}, status=400,
                   content_type="multipart/form-data; boundary=BoUnDaRyStRiNg")

    def test_unreadable_values_name_their_field(self):
        found = self._refused("POST", "categories/", {"name": "a\x00b", "colour": 1, "note": {"a": 1}})
        self.assertEqual([field for field, _message in found], ["name", "colour", "note"])

    def test_a_wrong_value_is_refused_where_it_is(self):
        item, blueprint = f"items/{self.sensor_a.pk}/", f"item-blueprints/{self.sensor.pk}/"
        for method, path, data, field in (
                ("POST", "items/", {}, "item_blueprint_name"),
                ("POST", "items/", {"item_blueprint_name": {"id": 1}}, "item_blueprint_name"),
                ("PATCH", item, {"faulty": "maybe"}, "faulty"),
                ("PATCH", item, {"customer_name": "Nope"}, "customer_name"),
                ("POST", f"items/{self.screw_lot.pk}/adjust/", {"amuont": 5}, "amuont"),
                ("PUT", blueprint + "suppliers/", [{"supplier_name": "Acme", "price": 5}], "[0].price"),
                ("PUT", blueprint + "suppliers/", [{"supplier_name": "Acme", "prices": [{"min_qty": "x"}]}],
                 "[0].prices[0].min_qty"),
                ("PUT", blueprint + "custom-fields/", [{"label": "A", "unique": "maybe"}], "[0]"),
                ("GET", "invoices/?cf_x=1", None, "cf_x"),
                ("GET", "items/?deleted=true&kind=lot", None, "kind")):
            with self.subTest(path=path, data=data):
                self.assertEqual([found for found, _message in self._refused(method, path, data)], [field])
        self.assertEqual(BlueprintSupplier.objects.count(), 0)

    # The docs' curl commands send no Content-Type, and curl then calls the JSON a form.
    def test_json_sent_as_curl_sends_it_is_read(self):
        name = "Nuts & bolts + 5% = x"
        made = self._call("POST", "categories/", json.dumps({"name": name}), status=201,
                          content_type="application/x-www-form-urlencoded")
        self.assertEqual(made["name"], name)

    def test_the_last_slash_may_be_left_out(self):
        self._call("POST", "categories", {"name": "Nuts"}, status=201)

    def test_other_methods_and_unknown_addresses(self):
        self._call("DELETE", "categories/", status=405)
        self._call("GET", "categories/999999/", status=404)
        self._call("GET", "nothing/", status=404)

    def test_every_address_answers(self):
        wrong = []
        for name, route, model, view in api.ADDRESSES:
            if "GET" not in view.methods or "<int:row>" in route or name.endswith("_thumbnail"):
                continue
            obj = {"item": self.sensor_a, "itemblueprint": self.sensor, "assembly": self.kit_1,
                   "assemblyblueprint": self.kit, "invoice": self.invoice, "maintenance": self.service,
                   "category": self.category, "partner": self.acme, "location": self.warehouse}[model]
            resp = self.client.get("/api/v1/" + route.replace("<int:pk>", str(obj.pk)),
                                   headers={"Authorization": f"Bearer {self.token}"})
            if resp.status_code != 200:
                wrong.append(f"{route} {resp.status_code}")
        self.assertEqual(wrong, [])

    def test_a_sent_name_with_no_row_is_not_a_server_error(self):
        self.assertEqual(self._refused("POST", "items/", {"item_blueprint_name": "Nope"}),
                         [("item_blueprint_name", 'There is no item blueprint "Nope".')])


class ListTests(ApiTestCase):
    def _names(self, path):
        return [row["name"] for row in self._call("GET", path)["results"]]

    def test_search_filters_and_pages(self):
        Item.objects.create(blueprint=self.sensor, name="Sensor B", faulty=True, assigned_user=self.alice,
                            field_values={"serial": "SN-2"})
        self.assertEqual(self._names("items/"), ["Sensor B", "Screw lot", "Sensor A"])
        self.assertEqual(self._names("items/?q=sensor"), ["Sensor B", "Sensor A"])
        self.assertEqual(self._names("items/?kind=lot"), ["Screw lot"])
        self.assertEqual(self._names("items/?faulty=true"), ["Sensor B"])
        self.assertEqual(self._names("items/?item_blueprint_name=SENSOR&faulty=false"), ["Sensor A"])
        self.assertEqual(self._names("items/?assigned_to=alice@example.com"), ["Sensor B"])
        self.assertEqual(self._names("items/?assigned_to=main warehouse"), ["Screw lot", "Sensor A"])
        self.assertEqual(self._names("items/?cf_serial=sn-2"), ["Sensor B"])
        self.assertEqual(self._names("partners/?role=customer"), ["Customer"])

        page = self._call("GET", "items/?size=2&page=2")
        self.assertEqual((page["count"], page["pages"], [r["name"] for r in page["results"]]), (3, 2, ["Sensor A"]))

    def test_a_wrong_filter_is_refused_not_ignored(self):
        self.assertEqual([field for field, _m in self._refused("GET", "items/?colour=red&kind=box&faulty=maybe&cf_x=1")],
                         ["colour", "kind", "faulty", "cf_x"])
        for query in ("size=0", "size=1000", "page=x"):
            with self.subTest(query=query):
                self._call("GET", f"items/?{query}", status=400)

    def test_a_checkbox_field_filters_rows_without_a_value_as_no(self):
        FieldSchema.objects.create(entity="category", fields=[
            {"key": "heavy", "label": "Heavy", "type": "checkbox", "options": [], "unique": False}])
        Category.objects.create(name="Anvils", field_values={"heavy": True})
        self.assertEqual(self._names("categories/?cf_heavy=true"), ["Anvils"])
        self.assertEqual(self._names("categories/?cf_heavy=false"), ["Parts"])

    def test_a_list_reads_no_more_for_more_rows(self):
        for path, make in (
                ("items/", lambda i: Item.objects.create(blueprint=self.sensor, assigned_location=self.warehouse)),
                ("invoices/", lambda i: Invoice.objects.create(partner=self.acme)),
                ("maintenance/", lambda i: Maintenance.objects.create(serviced_assembly=self.kit_1)),
                ("assemblies/", lambda i: Assembly.objects.create(blueprint=self.kit, assigned_location=self.warehouse)),
                ("item-blueprints/", lambda i: ItemBlueprint.objects.create(name=f"Part {i}"))):
            with self.subTest(path=path):
                make(0)
                with CaptureQueriesContext(connection) as before:
                    self._call("GET", path)
                for i in range(1, 6):
                    make(i)
                with self.assertNumQueries(len(before)):
                    self._call("GET", path)


class RecordTests(ApiTestCase):
    def test_an_item_is_created_read_and_changed(self):
        made = self._call("POST", "items/", {
            "item_blueprint_name": "Sensor", "name": "Sensor X", "faulty": True, "assigned_to": "alice@example.com",
            "due_date": "2027-02-01", "cf_serial": "SN-9"}, status=201)
        self.assertEqual({k: made[k] for k in ("kind", "name", "faulty", "assigned_to", "due_date", "cf_serial",
                                               "customer_name", "note", "assembly_name", "created_by")},
                         {"kind": "individual", "name": "Sensor X", "faulty": True, "assigned_to": "alice@example.com",
                          "due_date": "2027-02-01", "cf_serial": "SN-9", "customer_name": None, "note": None,
                          "assembly_name": None, "created_by": "admin@example.com"})
        path = f"items/{made['id']}/"

        # What a request leaves out stays.
        changed = self._call("PATCH", path, {"faulty": False, "note": "Fixed"})
        self.assertEqual({**made, "faulty": False, "note": "Fixed", "edited_on": changed["edited_on"]}, changed)
        changed = self._call("PATCH", path, {"assigned_to": "Site A", "cf_serial": None})
        self.assertEqual((changed["assigned_to"], changed["due_date"], changed["cf_serial"]), ("Site A", "2027-02-01", None))
        changed = self._call("PATCH", path, {"assigned_to": "Main Warehouse"})
        self.assertEqual((changed["assigned_to"], changed["due_date"]), ("Main Warehouse", None))
        said = ActivityLog.objects.filter(entity_type="item", entity_id=made["id"]).order_by("id")
        self.assertEqual([row.message for row in said], ["created_at", "edited", "edited", "assigned", "assigned"])
        self.assertEqual({row.actor for row in said}, {self.admin})

    def test_dates_are_iso_whatever_the_system_format(self):
        SystemSettings.objects.filter(pk=1).update(date_format="DD.MM.YYYY")
        path = f"items/{self.sensor_a.pk}/"
        self.assertEqual(self._call("PATCH", path, {"assigned_to": "Site A", "due_date": "2027-02-01"})["due_date"],
                         "2027-02-01")
        self.assertEqual(self._refused("PATCH", path, {"due_date": "01.02.2027"}),
                         [("due_date", "Enter a date as YYYY-MM-DD.")])

    def test_refusals_name_the_field_and_change_nothing(self):
        path = f"items/{self.sensor_a.pk}/"
        self.assertEqual(self._refused("PATCH", path, {"name": "Screw lot"}),
                         [("name", "Another item already uses this name.")])
        self.assertEqual(self._refused("PATCH", path, {"item_blueprint_name": "Screw"}),
                         [("item_blueprint_name", "This field cannot be changed.")])
        self.assertEqual(self._refused("PATCH", path, {"customer_name": "Acme"}),
                         [("customer_name", "This partner is not a customer.")])
        self.assertEqual(self._refused("PATCH", path, {"due_date": "2027-02-01"})[0][0], None)
        self.assertEqual(self._refused("PATCH", path, {"assigned_to": None}), [("assigned_to", "Choose a location.")])
        self.assertEqual(self._refused("PATCH", path, {"colour": "red"}), [("colour", "Unknown field.")])
        Item.objects.create(blueprint=self.sensor, name="Sensor B", assigned_location=self.warehouse,
                            field_values={"serial": "SN-2"})
        self.assertEqual(self._refused("PATCH", path, {"cf_serial": "sn-2"})[0][0], "cf_serial")
        self.assertFalse(ActivityLog.objects.filter(entity_type="item", entity_id=self.sensor_a.pk).exists())

    def test_a_unique_value_may_be_sent_again(self):
        Item.objects.filter(pk=self.sensor_a.pk).update(field_values={"serial": "SN-1"})
        self._call("PATCH", f"items/{self.sensor_a.pk}/", {"cf_serial": "SN-1", "note": "x"})

    def test_a_member_is_placed_by_its_assembly(self):
        Item.objects.filter(pk=self.sensor_a.pk).update(assembly=self.kit_1, assigned_location=None)
        path = f"items/{self.sensor_a.pk}/"
        self.assertEqual((self._call("GET", path)["assigned_to"], self._call("GET", path)["assembly_name"]),
                         ("Main Warehouse", "Kit 1"))
        self.assertEqual(self._refused("PATCH", path, {"assigned_to": "Site A"}), [("assigned_to", "Part of an assembly")])
        self._call("PATCH", path, {"note": "x"})
        self.assertEqual(self._refused("DELETE", path), [(None, "Part of an assembly")])

    def test_a_lots_quantity_changes_by_adjusting(self):
        path = f"items/{self.screw_lot.pk}/"
        self.assertEqual(self._call("GET", path)["quantity"], 100)
        self.assertEqual(self._call("POST", path + "adjust/", {"amount": -30})["quantity"], 70)
        self.assertEqual(self._call("POST", path + "adjust/", {"amount": 5})["quantity"], 75)
        self.assertEqual(self._refused("POST", path + "adjust/", {"amount": -76}), [(None, "Only 75 on hand")])
        self.assertEqual(self._refused("POST", path + "adjust/", {"amount": 1.5}), [(None, "Whole numbers only")])
        for amount in (None, "NaN", "sNaN", 0, "x", 1e30):
            with self.subTest(amount=amount):
                self._call("POST", path + "adjust/", {"amount": amount}, status=400)
        self.assertEqual(self._refused("PATCH", path, {"quantity": 5})[0][0], "quantity")
        self.assertEqual(self._refused("POST", f"items/{self.sensor_a.pk}/adjust/", {"amount": 1}),
                         [(None, "Not a lot item")])
        self.assertEqual(self._call("GET", path)["quantity"], 75)

    def test_item_blueprints(self):
        self.assertEqual(self._refused("POST", "item-blueprints/", {"name": "Wire"})[0][0], "kind")
        made = self._call("POST", "item-blueprints/", {
            "kind": "lot", "name": "Wire", "unit": "m", "min_stock": 2.5, "category_name": "parts"}, status=201)
        self.assertEqual({k: made[k] for k in ("kind", "unit", "min_stock", "category_name", "in_stock", "total")},
                         {"kind": "lot", "unit": "m", "min_stock": 2.5, "category_name": "Parts", "in_stock": 0, "total": 0})
        path = f"item-blueprints/{made['id']}/"
        changed = self._call("PATCH", path, {"min_stock": None, "category_name": None})
        self.assertEqual((changed["min_stock"], changed["category_name"], changed["unit"]), (None, None, "m"))
        self.assertEqual(self._call("GET", f"item-blueprints/{self.screw.pk}/")["in_stock"], 100)
        self.assertEqual(self._refused("DELETE", f"item-blueprints/{self.screw.pk}/"), [(None, "In use")])

    def test_assemblies(self):
        made = self._call("POST", "assemblies/", {"assembly_blueprint_name": "Kit"}, status=201)
        self.assertEqual((made["status"], made["name"]), ("not_started", f"Kit #{made['id']}"))
        path = f"assemblies/{made['id']}/"
        self.assertEqual(self._call("PATCH", path, {"status": "in_progress"})["status"], "in_progress")
        self.assertEqual(self._refused("PATCH", path, {"status": "completed"}), [("status", "Some items are still missing.")])
        self.assertEqual(ActivityLog.objects.filter(entity_type="assembly", entity_id=made["id"]).latest("id").params["state"],
                         "In progress")

    def test_assembly_blueprints(self):
        made = self._call("POST", "assembly-blueprints/", {"name": "Box", "min_buildable": 3}, status=201)
        self.assertEqual(made["min_buildable"], 3)
        self.assertEqual(self._call("PATCH", f"assembly-blueprints/{made['id']}/", {"name": "Crate"})["min_buildable"], 3)

    def test_invoices(self):
        made = self._call("POST", "invoices/", {
            "type": "sale", "customer_name": "Customer", "assigned_to": "Site A", "date": "2026-12-01"}, status=201)
        self.assertEqual({k: made[k] for k in ("name", "type", "supplier_name", "customer_name", "assigned_to", "payment",
                                               "total", "date")},
                         {"name": f"Invoice #{made['id']}", "type": "sale", "supplier_name": None,
                          "customer_name": "Customer", "assigned_to": "Site A", "payment": "unpaid", "total": 0,
                          "date": "2026-12-01"})
        path = f"invoices/{made['id']}/"
        changed = self._call("PATCH", path, {"payment": "paid", "assigned_to": None})
        self.assertEqual((changed["payment"], changed["assigned_to"], changed["customer_name"]), ("paid", None, "Customer"))
        self.assertEqual(Invoice.objects.get(pk=made["id"]).name, "")
        self.assertEqual(self._refused("PATCH", path, {"type": "purchase"})[0][0], "type")
        self.assertEqual(self._refused("PATCH", path, {"supplier_name": "Acme"}),
                         [(None, "Fill supplier_name only on a row whose type is purchase.")])

    def test_maintenance(self):
        made = self._call("POST", "maintenance/", {
            "serviced": "Kit 1", "maintainer": ["alice@example.com", "admin@example.com"]}, status=201)
        self.assertEqual((made["serviced"], made["maintainer"], made["status"], made["completed_on"]),
                         ("Kit 1", ["admin@example.com", "alice@example.com"], "planned", None))
        path = f"maintenance/{made['id']}/"
        done = self._call("PATCH", path, {"status": "done", "completed_on": "2026-12-05", "serviced": "Sensor A"})
        self.assertEqual((done["status"], done["completed_on"], done["serviced"], done["maintainer"]),
                         ("done", "2026-12-05", "Sensor A", made["maintainer"]))
        self.assertEqual(self._call("PATCH", path, {"completed_on": "2026-12-06"})["completed_on"], "2026-12-06")
        self.assertEqual(self._call("PATCH", path, {"maintainer": "Acme"})["maintainer"], "Acme")
        self.assertEqual(self._call("PATCH", path, {"maintainer": "The neighbour"})["maintainer"], "The neighbour")
        self.assertIsNone(self._call("PATCH", path, {"status": "planned"})["completed_on"])
        self.assertEqual(self._refused("PATCH", path, {"completed_on": "2026-12-05"})[0][0], None)

    def test_partners_and_locations(self):
        made = self._call("POST", "partners/", {"name": "Globex", "role": ["supplier", "customer"]}, status=201)
        self.assertEqual(made["role"], ["supplier", "customer"])
        self.assertEqual(self._call("PATCH", f"partners/{made['id']}/", {"role": ["customer"]})["role"], ["customer"])
        self.assertEqual(self._refused("PATCH", f"partners/{self.acme.pk}/", {"role": ["customer"]})[0][0], "role")

        made = self._call("POST", "locations/", {"name": "Van", "warehouse": False, "latitude": 48.148598}, status=201)
        self.assertEqual((made["warehouse"], made["latitude"], made["longitude"]), (False, 48.148598, None))
        self.assertEqual(self._refused("PATCH", f"locations/{self.warehouse.pk}/", {"warehouse": False}),
                         [("warehouse", "This field cannot be changed.")])
        self.assertEqual(self._refused("DELETE", f"locations/{self.warehouse.pk}/"),
                         [(None, "Cannot delete the default location")])

    def test_a_lists_own_custom_fields(self):
        FieldSchema.objects.create(entity="category", fields=[
            {"key": "since", "label": "Since", "type": "date", "options": [], "unique": False},
            {"key": "size", "label": "Size", "type": "dropdown", "options": ["S", "L"], "unique": False}])
        made = self._call("POST", "categories/", {"name": "Nuts", "cf_since": "2026-01-02", "cf_size": "L"}, status=201)
        self.assertEqual((made["cf_since"], made["cf_size"]), ("2026-01-02", "L"))
        changed = self._call("PATCH", f"categories/{made['id']}/", {"cf_size": None})
        self.assertEqual((changed["cf_since"], changed["cf_size"]), ("2026-01-02", None))
        self.assertEqual(self._refused("PATCH", f"categories/{made['id']}/", {"cf_size": "XL"})[0][0], "cf_size")

    def test_deleting_and_restoring(self):
        for path, obj in (("items", self.sensor_a), ("maintenance", self.service), ("invoices", self.invoice),
                          ("assemblies", self.kit_1), ("assembly-blueprints", self.kit), ("categories", None)):
            with self.subTest(path=path):
                obj = obj or Category.objects.create(name="Nuts")
                self._call("DELETE", f"{path}/{obj.pk}/", status=204)
                self._call("GET", f"{path}/{obj.pk}/", status=404)
                self.assertEqual([r["id"] for r in self._call("GET", f"{path}/?deleted=true")["results"]], [obj.pk])
        self.assertEqual(self._refused("POST", f"assemblies/{self.kit_1.pk}/restore/"), [(None, "Restore Kit first")])
        self._call("POST", f"assembly-blueprints/{self.kit.pk}/restore/")
        self.assertEqual(self._call("POST", f"assemblies/{self.kit_1.pk}/restore/")["name"], "Kit 1")
        self.assertEqual(self._refused("POST", f"assemblies/{self.kit_1.pk}/restore/"), [(None, "Nothing restored")])

    def test_an_assembly_goes_and_returns_with_its_contents(self):
        self._call("POST", f"assemblies/{self.kit_1.pk}/items/", {"item_name": "Sensor A"}, status=201)
        self._call("DELETE", f"assemblies/{self.kit_1.pk}/?contents=true", status=204)
        self._call("GET", f"items/{self.sensor_a.pk}/", status=404)
        self._call("POST", f"assemblies/{self.kit_1.pk}/restore/?contents=true")
        self.assertEqual(self._call("GET", f"items/{self.sensor_a.pk}/")["assembly_name"], "Kit 1")


class TabTests(ApiTestCase):
    def test_suppliers(self):
        path = f"item-blueprints/{self.screw.pk}/suppliers/"
        put = [{"supplier_name": "Acme", "lead_time_days": 5, "supplier_code": "AC-1",
                "prices": [{"min_qty": 100, "unit_price": 0.05}, {"min_qty": 1, "unit_price": 0.08}]}]
        self.assertEqual(self._call("PUT", path, put), [{**put[0], "prices": put[0]["prices"][::-1]}])
        option, tiers = BlueprintSupplier.objects.get(), set(PriceTier.objects.values_list("pk", flat=True))

        # The same rows are changed, not replaced, and a list without a tier at 1 gets one with no price.
        put[0]["prices"] = [{"min_qty": 100, "unit_price": 0.04}]
        found = self._call("PUT", path, put)
        self.assertEqual(found[0]["prices"], [{"min_qty": 1, "unit_price": None}, {"min_qty": 100, "unit_price": 0.04}])
        self.assertEqual((BlueprintSupplier.objects.get(), set(PriceTier.objects.values_list("pk", flat=True))),
                         (option, tiers))
        self.assertEqual(self._refused("PUT", path, [{"supplier_name": "Nope"}])[0][0], "[0].supplier_name")
        self.assertEqual([f for f, _m in self._refused("PUT", path, [
            {"supplier_name": "Acme", "lead_time_days": -1, "prices": [{"min_qty": 1}, {"min_qty": 1.5, "unit_price": "x"}]}])],
            ["[0].lead_time_days", "[0].prices[1].min_qty", "[0].prices[1].unit_price"])
        self.assertEqual(self._refused("PUT", path, [{"supplier_name": "Acme"}, {"supplier_name": "Acme"}])[0][0],
                         "[1].supplier_name")
        for body in ([5], [{"supplier_name": "Acme", "prices": 5}], [{"supplier_name": "Acme", "prices": [5]}],
                     [{"supplier_name": "Acme", "prices": [{"min_qty": "sNaN"}]}]):
            with self.subTest(body=body):
                self._call("PUT", path, body, status=400)
        self.assertEqual(self._call("PUT", path, []), [])

    def test_a_blueprints_custom_fields(self):
        path = f"item-blueprints/{self.sensor.pk}/custom-fields/"
        self.assertEqual(self._call("GET", path), [SERIAL])
        put = [{"label": "serial", "unique": True}, {"label": "Colour", "type": "dropdown", "options": ["Red", "Blue"]}]
        self.assertEqual([(f["key"], f["label"], f["type"]) for f in self._call("PUT", path, put)],
                         [("serial", "serial", "text"), ("colour", "Colour", "dropdown")])
        self.assertEqual([f for f, _m in self._refused("PUT", path, [{"label": "A", "options": ["x"]}])], ["[0].options"])
        self.assertEqual([f for f, _m in self._refused("PUT", path, [{"label": "A"}, {"label": "a"}])], ["[1].label"])
        self.assertEqual([f for f, _m in self._refused("PUT", path, [{"label": "A", "type": "colour"}])], ["[0].type"])
        self.assertEqual([f for f, _m in self._refused("PUT", path, [{"label": ""}])], ["[0].label"])

        # Leaving out a field that holds values has to be said twice.
        Item.objects.filter(pk=self.sensor_a.pk).update(field_values={"serial": "SN-1"})
        self.assertIn("1 record", self._refused("PUT", path, [])[0][1])
        self.assertEqual(self._call("PUT", path + "?confirm=true", []), [])
        self.sensor_a.refresh_from_db()
        self.assertEqual(self.sensor_a.field_values, {})

    def test_a_lists_custom_fields(self):
        self._call("PUT", "categories/custom-fields/", [{"label": "Shelf"}])
        self.assertEqual(FieldSchema.fields_for(Category)[0]["key"], "shelf")
        Category.objects.create(name="Nuts", field_values={"shelf": "A1"})
        self._call("PUT", "categories/custom-fields/", [], status=400)
        self._call("PUT", "categories/custom-fields/?confirm=true", [])
        self.assertEqual(FieldSchema.fields_for(Category), [])

    def test_assembly_items(self):
        path = f"assemblies/{self.kit_1.pk}/"
        self.assertEqual([(m["item_blueprint_name"], m["quantity"], m["in_stock"]) for m in self._call("GET", path + "missing/")],
                         [("Sensor", 1, 1), ("Screw", 10, 100)])
        self._call("POST", path + "items/", {"item_name": "Sensor A"}, status=201)
        found = self._call("POST", path + "items/", {"item_name": "Screw lot", "quantity": 4}, status=201)
        self.assertEqual({(m["name"], m["quantity"], m["unit"]) for m in found}, {("Sensor A", 1, None), ("Screw lot", 4, "pcs")})
        self.assertEqual(self._refused("POST", path + "items/", {"item_name": "Screw lot", "quantity": 7}),
                         [(None, "Only 6 pcs needed")])
        self.assertEqual(self._call("POST", path + "missing/", {"item_blueprint_name": "Screw", "quantity": 6}, status=201), [])
        self._call("DELETE", path + f"items/{self.sensor_a.pk}/", status=204)
        self._call("DELETE", path + f"items/{self.screw_lot.pk}/", status=204)
        self._call("DELETE", path + f"items/{self.screw_lot.pk}/", status=404)
        self.assertEqual(self._call("GET", path + "items/"), [])
        self.screw_lot.refresh_from_db()
        self.assertEqual(self.screw_lot.quantity, 106)

    def test_blueprint_materials(self):
        path = f"assembly-blueprints/{self.kit.pk}/blueprints/"
        ItemBlueprint.objects.create(name="Lid")
        found = self._call("POST", path, {"item_blueprint_name": "Lid", "amount": 2}, status=201)
        self.assertEqual([(m["item_blueprint_name"], m["amount"], m["unit"]) for m in found],
                         [("Sensor", 1, None), ("Screw", 10, "pcs"), ("Lid", 2, None)])
        self.assertEqual(self._refused("POST", path, {"item_blueprint_name": "Lid", "amount": 2}),
                         [("item_blueprint_name", "This blueprint is already added.")])
        row = path + f"{found[2]['id']}/"
        self.assertEqual(self._call("PATCH", row, {"amount": 3})[2]["amount"], 3)
        self.assertEqual(self._refused("PATCH", row, {"amount": 1.5}), [(None, "Whole numbers only")])
        self._call("DELETE", row, status=204)
        self._call("DELETE", row, status=404)

    def test_a_purchases_lines(self):
        path = f"invoices/{self.invoice.pk}/"
        self._call("POST", path + "lines/", {"item_blueprint_name": "Sensor", "quantity": 2, "unit_price": 10}, status=201)
        self._call("POST", path + "lines/", {"item_name": "Sensor A", "unit_price": 9.5}, status=201)
        self._call("POST", path + "lines/", {"item_name": "Screw lot", "quantity": 50, "unit_price": 0.1}, status=201)
        self._call("POST", path + "lines/", {"description": "Glue", "quantity": 1, "unit_price": 3}, status=201)
        found = self._call("POST", path + "lines/", {"shipping": 5, "vat": "20%"}, status=201)
        self.assertEqual([(r["name"], r["stock"], r["quantity"], r["total"]) for r in found],
                         [("Sensor", "pending", 2, 20), ("Sensor", "linked", 1, 9.5), ("Screw", "linked", 50, 5),
                          ("Glue", "other", 1, 3), ("Shipping", "other", 1, 5), ("VAT 20 %", "other", 1, 8.5)])
        self.assertEqual(self._call("GET", path)["total"], 51)

        rows = {r["name"] + r["stock"]: path + f"lines/{r['id']}/" for r in found}
        self.assertEqual(self._call("PATCH", rows["Sensorpending"], {"quantity": 3, "unit_price": 11})[0]["total"], 33)
        self.assertEqual(self._refused("PATCH", rows["Sensorlinked"], {"quantity": 3}),
                         [("quantity", "This field cannot be changed.")])
        self.assertEqual(self._refused("PATCH", rows["Glueother"], {"unit_price": -1})[0][0], "unit_price")
        self._call("DELETE", rows["Glueother"], status=204)
        self._call("DELETE", rows["Glueother"], status=404)
        self._call("PATCH", rows["Glueother"], {"quantity": 2}, status=404)
        self.assertEqual(self._call("POST", path + "create-items/", status=201)[0]["stock"], "created")
        self.assertEqual(Item.objects.filter(blueprint=self.sensor).count(), 4)
        self.assertEqual(self._refused("POST", path + "create-items/"), [(None, "Nothing to create")])
        for body in ({}, {"quantity": 1}, {"item_name": "Sensor A", "description": "x"}):
            with self.subTest(body=body):
                self._call("POST", path + "lines/", body, status=400)

    def test_a_sale_takes_stock(self):
        Assembly.objects.filter(pk=self.kit_1.pk).update(status=Assembly.Status.COMPLETED)
        sale = Invoice.objects.create(type="sale", partner=self.customer)
        path = f"invoices/{sale.pk}/lines/"
        self.assertIsNone(self._refused("POST", path, {"item_name": "Sensor A", "unit_price": 20})[0][0])
        self._call("PATCH", f"invoices/{sale.pk}/", {"assigned_to": "Site A"})
        self._call("POST", path, {"item_name": "Sensor A", "unit_price": 20}, status=201)
        self._call("POST", path, {"assembly_name": "Kit 1", "unit_price": 90}, status=201)
        self._call("POST", path, {"item_name": "Screw lot", "quantity": 40, "unit_price": 1}, status=201)
        sold = self._call("GET", f"items/{self.sensor_a.pk}/")
        self.assertEqual((sold["sale_name"], sold["assigned_to"], sold["customer_name"]),
                         (f"Invoice #{sale.pk}", "Site A", "Customer"))
        self.screw_lot.refresh_from_db()
        self.assertEqual(self.screw_lot.quantity, 60)

    def test_checklist(self):
        path = f"maintenance/{self.service.pk}/checklist/"
        rows = [{"text": "Oil", "done": True}, {"text": "Clean", "done": False}]
        self.assertEqual(self._call("PUT", path, [rows[0], {"text": " Clean "}]), rows)
        self.assertEqual(self._refused("PUT", path, [{"text": ""}])[0][0], "[0].text")
        self.assertEqual(self._refused("PUT", path, [{"text": "x" * 301}])[0][0], "[0].text")
        self.assertEqual(self._refused("PUT", path, [{"text": "x", "done": "maybe"}])[0][0], "[0].done")
        self.assertEqual(self._call("GET", path), rows)


class FileTests(LocalMediaMixin, ApiTestCase):
    def _send(self, path, name, content, status=201, **fields):
        resp = self.client.post(f"/api/v1/{path}", {"file": SimpleUploadedFile(name, content), **fields},
                                headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual(resp.status_code, status, resp.content)
        return resp.json()

    def _bytes(self, address):
        resp = self.client.get(address, headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual(resp.status_code, 200)
        return b"".join(resp.streaming_content), resp["Content-Disposition"]

    def test_files(self):
        path = f"invoices/{self.invoice.pk}/files/"
        made = self._send(path, "invoice.pdf", b"%PDF", note="Original")
        self.assertEqual((made["name"], made["size"], made["note"], made["created_by"]),
                         ("invoice.pdf", 4, "Original", "admin@example.com"))
        self.assertEqual(self._call("GET", path), [made])
        self.assertEqual(self._bytes(made["address"]), (b"%PDF", 'attachment; filename="invoice.pdf"'))
        self._send(path, "virus.exe", b"MZ", status=400)
        self._call("POST", path, {}, status=400)
        self._call("GET", f"invoices/{self.invoice.pk}/files/{made['id'] + 1}/", status=404)

        # Another record's file is not this one's.
        self._call("GET", f"items/{self.sensor_a.pk}/files/{made['id']}/", status=404)
        self._call("DELETE", f"{path}{made['id']}/", status=204)
        self.assertFalse(Attachment.objects.exists())

    def test_gallery(self):
        path = f"items/{self.sensor_a.pk}/gallery/"
        made = self._send(path, "photo.png", _png())
        self.assertEqual(self._bytes(made["address"])[0], _png())
        self._send(path, "photo.png", b"not a picture", status=400)
        self._call("DELETE", f"{path}{made['id']}/", status=204)
        self.assertFalse(GalleryImage.objects.exists())

    def test_thumbnail(self):
        path = f"items/{self.sensor_a.pk}/thumbnail/"
        self._call("GET", path, status=404)
        shown = self._send(path, "photo.png", _png(), status=200)
        self.assertTrue(shown["thumbnail"].endswith(f"/api/v1/{path}"))
        self.assertEqual(Image.open(io.BytesIO(self._bytes(shown["thumbnail"])[0])).size, (30, 30))
        self._send(path, "photo.png", b"not a picture", status=400)
        self._call("PATCH", f"items/{self.sensor_a.pk}/", {"note": "x"})
        self.assertIsNotNone(self._call("GET", f"items/{self.sensor_a.pk}/")["thumbnail"])
        self._call("DELETE", path, status=204)
        self.assertIsNone(self._call("GET", f"items/{self.sensor_a.pk}/")["thumbnail"])


class IndexTests(ApiTestCase):
    # A program reads the fields from here, so each one told must be taken.
    def test_every_told_field_is_taken(self):
        found = self._call("GET", "")["lists"]
        self.assertEqual(list(found), [path for path, _model, _name in api.LISTS])
        wrong = []
        for path, told in found.items():
            sets = told["fields"].items() if path == "items" else [("", told["fields"])]
            for kind, fields in sets:
                body = {f["name"]: None for f in fields if f["name"] != "status" or path != "assemblies"}
                body.update({"items": {"item_blueprint_name": "Screw" if kind == "lot" else "Sensor"},
                             "item-blueprints": {"kind": "lot"},
                             "assemblies": {"assembly_blueprint_name": "Kit"}}.get(path, {}))
                resp = self.client.post(f"/api/v1/{path}/", json.dumps(body), content_type="application/json",
                                        headers={"Authorization": f"Bearer {self.token}"})
                wrong += [f"{path} {kind} {e}" for e in resp.json().get("errors", []) if "Unknown" in e["message"]]
        self.assertEqual(wrong, [])

    def test_every_tab_tells_its_columns(self):
        bodies = {name: list(view.body) for name, _route, _model, view in api.ADDRESSES}
        for name, kind, what in (("api_assembly_items", "assembly", "members"),
                                 ("api_assembly_missing", "assembly", "missing"),
                                 ("api_assembly_blueprint_blueprints", "assemblyblueprint", "materials")):
            with self.subTest(name=name):
                self.assertEqual(bodies[name], [c["name"] for c in api.pages._import_columns(kind, what=what)][1:])
        lines = {c["name"] for what in ("new", "existing", "lot", "assembly", "nonstock", "vat_shipping")
                 for c in api.pages._import_columns("invoice", what=what)} - {"invoice_name"}
        self.assertEqual(set(bodies["api_invoice_lines"]), lines)
