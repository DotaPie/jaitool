# ---------------------------------------------------------------------------
# Import from CSV: every template, one real file per list and per part, the rules a file is held to,
# and the reader's handling of what Excel saves.
# The templates are walked from views._IMPORTS, so a new list or part is covered without a new test.
# ---------------------------------------------------------------------------
import csv
import io
import tempfile
from decimal import Decimal
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.messages import get_messages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from accounts.perms import Level
from core import csv_import, export
from core.models import FieldSchema, SystemSettings
from inventory import views
from inventory.forms import InvoiceItemForm
from inventory.models import (Assembly, AssemblyBlueprint, BlueprintMaterial, BlueprintSupplier, Category, Invoice,
                              InvoiceLine, Item, ItemBlueprint, ItemPlacement, Location, Maintenance, Partner, PriceTier)

SERIAL = {"key": "serial", "label": "Serial", "type": "text", "options": [], "unique": True}


def _csv(rows):
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode()


def _route(kind):
    return reverse(views._IMPORTS[kind]["route"].replace("_list", "_import"))


def _templates():
    for kind, spec in views._IMPORTS.items():
        for what in spec.get("parts") or [""]:
            for variant in dict(views._import_variants(what) or ()) or [""]:
                yield kind, what, variant


def _toasts(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


# Geocoding off: a location saved with an address alone would ask the internet for its coordinates.
@override_settings(MAP_GEOCODING=False)
class ImportTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")
        cls.alice = User.objects.create_user(email="alice@example.com", first_name="Alice", last_name="A")
        cls.warehouse = Location.objects.create(name="Main Warehouse")
        cls.site = Location.objects.create(name="Site A", warehouse=False)
        SystemSettings.objects.update_or_create(pk=1, defaults={"default_item_location": cls.warehouse})
        cls.acme = Partner.objects.create(name="Acme", is_manufacturer=True)
        cls.category = Category.objects.create(name="Parts")
        cls.customer = Partner.objects.create(name="Customer", is_supplier=False, is_customer=True)
        cls.sensor = ItemBlueprint.objects.create(name="Sensor", category=cls.category, custom_fields=[SERIAL])
        cls.screw = ItemBlueprint.objects.create(name="Screw", tracking=ItemBlueprint.Tracking.LOT)
        cls.kit = AssemblyBlueprint.objects.create(name="Kit")
        BlueprintMaterial.objects.create(assembly_blueprint=cls.kit, item_blueprint=cls.sensor, qty=Decimal("1"))
        BlueprintMaterial.objects.create(assembly_blueprint=cls.kit, item_blueprint=cls.screw, qty=Decimal("10"))
        cls.sensor_a = Item.objects.create(blueprint=cls.sensor, name="Sensor A", assigned_location=cls.warehouse)
        cls.screw_lot = Item.objects.create(blueprint=cls.screw, name="Screw lot", quantity=Decimal("100"),
                                            assigned_location=cls.warehouse)
        cls.kit_1 = Assembly.objects.create(blueprint=cls.kit, name="Kit 1", assigned_location=cls.warehouse)
        cls.invoice = Invoice.objects.create(name="INV-1", partner=cls.acme)
        cls.service = Maintenance.objects.create(name="Service 1", serviced_assembly=cls.kit_1)

    def setUp(self):
        self.client.force_login(self.admin)

    def _import(self, kind, rows=None, what="", raw=None):
        # A toast waits in the session until a full page shows it: drop earlier ones, so a check reads only this one's.
        session = self.client.session
        session.pop("_messages", None)
        session.save()
        data = {"file": SimpleUploadedFile("import.csv", raw if raw is not None else _csv(rows), "text/csv")}
        if what:
            data["what"] = what
        return self.client.post(_route(kind), data)

    def _errors(self, resp):
        if resp.status_code != 200 or resp.context is None:
            return []
        return [(row, column, str(msg)) for row, column, msg in resp.context["errors"]]

    def assertImported(self, resp, n):
        self.assertEqual(resp.status_code, 302, (self._errors(resp), _toasts(resp)))
        self.assertIn("%d row%s imported" % (n, "" if n == 1 else "s"), _toasts(resp))

    def assertRefused(self, resp, *errors):
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(self._errors(resp), list(errors))
        self.assertIn("Nothing imported", _toasts(resp))


# Uploads go to a folder made for the test, never the media store.
class LocalMediaMixin:
    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        storages = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage",
                                                     "OPTIONS": {"location": tmp.name}}}
        overridden = override_settings(STORAGES=storages, MEDIA_STORAGE_BACKEND="local", MEDIA_SENDFILE_HEADER="")
        overridden.enable()
        self.addCleanup(overridden.disable)


class TemplateTests(ImportTestCase):
    def test_every_template_downloads_and_its_columns_import(self):
        wrong = []
        for kind, what, variant in _templates():
            query = urlencode({"template": 1, **({"what": what} if what else {}),
                               **({"variant": variant} if variant else {})})
            resp = self.client.get(f"{_route(kind)}?{query}")
            if resp.status_code != 200 or not resp["Content-Type"].startswith("text/csv"):
                wrong.append(f"{kind}/{what}/{variant}: template answered {resp.status_code}")
                continue
            header = next(csv.reader(io.StringIO(resp.content.decode("utf-8-sig"))))
            resp = self._import(kind, [header, ["x"] + [""] * (len(header) - 1)], what=what)
            wrong += [f"{kind}/{what}/{variant}: {column} {msg}" for row, column, msg in self._errors(resp) if row == 1]
        self.assertEqual(wrong, [])

    def test_a_blueprint_template_lists_its_custom_fields(self):
        resp = self.client.get(f"{_route('individual')}?template=1&blueprint={self.sensor.pk}")
        self.assertIn("cf_serial", resp.content.decode("utf-8-sig"))


class RecordImportTests(ImportTestCase):
    def test_categories(self):
        self.assertImported(self._import("category", [["name", "note"], ["Bolts", "M6 and M8"], ["Nuts", ""]]), 2)
        self.assertEqual(Category.objects.get(name="Bolts").note, "M6 and M8")
        self.assertTrue(Category.objects.filter(name="Nuts").exists())

    def test_partners(self):
        rows = [["name", "role"], ["Bolt Co", "manufacturer"], ["Shop", ""], ["Globex", "supplier|customer"]]
        self.assertImported(self._import("partner", rows), 3)
        self.assertEqual([Partner.objects.get(name=n).role for n in ("Bolt Co", "Shop", "Globex")],
                         [["manufacturer"], ["supplier"], ["supplier", "customer"]])

    def test_a_partner_needs_a_role_it_has(self):
        self.assertRefused(self._import("partner", [["name", "role"], ["Bolt Co", "seller"]]),
                           (2, "role", "Select a valid choice. seller is not one of the available choices."))
        rows = [["name", "supplier_name"], ["INV-2", "Customer"]]
        self.assertRefused(self._import("invoice", rows), (2, "supplier_name", "This partner is not a supplier."))

    def test_locations(self):
        rows = [["name", "warehouse", "latitude", "longitude"], ["Van", "false", "48,1486", "17,1077"],
                ["Store", "", "", ""]]
        self.assertImported(self._import("location", rows), 2)
        van = Location.objects.get(name="Van")
        self.assertFalse(van.warehouse)
        self.assertEqual((van.latitude, van.longitude), (Decimal("48.1486"), Decimal("17.1077")))
        self.assertTrue(Location.objects.get(name="Store").warehouse)

    def test_item_blueprints(self):
        rows = [["name", "category_name", "manufacturer_name", "min_stock"], ["Relay", "parts", "Acme", "2"]]
        self.assertImported(self._import("individual_blueprints", rows), 1)
        relay = ItemBlueprint.objects.get(name="Relay")
        self.assertEqual((relay.tracking, relay.category, relay.manufacturer, relay.min_stock),
                         (ItemBlueprint.Tracking.INDIVIDUAL, self.category, self.acme, Decimal("2")))

        self.assertImported(self._import("lot_blueprints", [["name", "unit", "min_stock"], ["Cable", "m", "12,5"]]), 1)
        cable = ItemBlueprint.objects.get(name="Cable")
        self.assertEqual((cable.tracking, cable.unit, cable.min_stock),
                         (ItemBlueprint.Tracking.LOT, "m", Decimal("12.5")))

    def test_assembly_blueprints(self):
        self.assertImported(self._import("assemblyblueprint", [["name", "min_buildable"], ["Big kit", "3"]]), 1)
        self.assertEqual(AssemblyBlueprint.objects.get(name="Big kit").min_buildable, 3)

    def test_individual_items(self):
        rows = [["item_blueprint_name", "name", "reserved", "customer_name", "assigned_to", "due_date", "cf_serial"],
                ["Sensor", "Sensor B", "true", "Customer", "Main Warehouse", "", "SN-1"],
                ["sensor", "Sensor C", "", "", "Site A", "2027-01-31", "SN-2"],
                ["Sensor", "Sensor D", "", "", "alice@example.com", "", ""],
                ["Sensor", "", "", "", "", "", ""]]
        self.assertImported(self._import("individual", rows), 4)
        b, c, d = (Item.objects.get(name=n) for n in ("Sensor B", "Sensor C", "Sensor D"))
        self.assertEqual((b.reserved, b.customer, b.assigned_location, b.field_values["serial"]),
                         (True, self.customer, self.warehouse, "SN-1"))
        self.assertEqual((c.assigned_location, c.due_date.isoformat()), (self.site, "2027-01-31"))
        self.assertEqual((d.assigned_user, d.assigned_location), (self.alice, None))
        unnamed = Item.objects.filter(blueprint=self.sensor).exclude(
            name__in=["Sensor A", "Sensor B", "Sensor C", "Sensor D"]).get()
        self.assertEqual(unnamed.assigned_location, self.warehouse)

    def test_lot_items(self):
        rows = [["item_blueprint_name", "name", "quantity", "assigned_to"], ["Screw", "Screw box", "250", ""]]
        self.assertImported(self._import("lot", rows), 1)
        box = Item.objects.get(name="Screw box")
        self.assertEqual((box.quantity, box.assigned_location), (Decimal("250"), self.warehouse))

    def test_assemblies(self):
        rows = [["assembly_blueprint_name", "name", "customer_name", "assigned_to"], ["Kit", "Kit 2", "Customer", ""]]
        self.assertImported(self._import("assembly", rows), 1)
        kit = Assembly.objects.get(name="Kit 2")
        self.assertEqual((kit.blueprint, kit.customer, kit.assigned_location), (self.kit, self.customer, self.warehouse))

    def test_invoices(self):
        rows = [["name", "supplier_name", "date", "payment", "delivery"],
                ["INV-2", "Acme", "2026-11-30", "paid", "delivered"]]
        self.assertImported(self._import("invoice", rows), 1)
        inv = Invoice.objects.get(name="INV-2")
        self.assertEqual((inv.type, inv.partner, inv.date.isoformat(), inv.payment, inv.delivery),
                         ("purchase", self.acme, "2026-11-30", "paid", "delivered"))

    def test_a_sale_names_its_customer(self):
        rows = [["name", "type", "customer_name"], ["SALE-1", "sale", "Customer"]]
        self.assertImported(self._import("invoice", rows), 1)
        inv = Invoice.objects.get(name="SALE-1")
        self.assertEqual((inv.type, inv.partner), ("sale", self.customer))

    def test_maintenance(self):
        rows = [["name", "serviced", "status", "completed_on", "maintainer"],
                ["Service 2", "Kit 1", "done", "2026-11-01", "Acme"],
                ["Service 3", "Sensor A", "", "", "alice@example.com|admin@example.com"],
                ["Service 4", "Kit 1", "in_progress", "", "Local electrician"]]
        self.assertImported(self._import("maintenance", rows), 3)
        two, three, four = (Maintenance.objects.get(name=n) for n in ("Service 2", "Service 3", "Service 4"))
        self.assertEqual((two.serviced_assembly, two.status, two.completed_on.isoformat(), two.maintainer,
                          two.maintainer_partner), (self.kit_1, "done", "2026-11-01", "partner", self.acme))
        self.assertEqual((three.serviced_item, three.status, three.maintainer), (self.sensor_a, "planned", "users"))
        self.assertEqual(set(three.maintainer_users.all()), {self.alice, self.admin})
        self.assertEqual((four.maintainer, four.maintainer_other), ("other", "Local electrician"))

    def test_users(self):
        rows = [["email", "first_name", "last_name"], ["carol@example.com", "Carol", "C"]]
        self.assertImported(self._import("user", rows), 1)
        carol = User.objects.get(email="carol@example.com")
        self.assertFalse(carol.is_superuser)
        self.assertFalse(carol.has_usable_password())
        self.assertEqual(carol.level("items"), Level.NONE)


class PartImportTests(ImportTestCase):
    def _tiers(self, blueprint):
        option = BlueprintSupplier.objects.get(blueprint=blueprint, supplier=self.acme)
        tiers = {t.min_qty: t.unit_price for t in PriceTier.objects.filter(blueprint_supplier=option)}
        return option.lead_time_days, option.supplier_code, tiers

    def test_prices(self):
        rows = [["item_blueprint_name", "supplier_name", "lead_time_days", "supplier_code", "min_qty", "unit_price"],
                ["Sensor", "Acme", "5", "AC-1", "1", "2,50"], ["Sensor", "Acme", "5", "AC-1", "10", "2.00"]]
        self.assertImported(self._import("individual_blueprints", rows, what="prices"), 2)
        self.assertEqual(self._tiers(self.sensor), (5, "AC-1", {Decimal("1"): Decimal("2.5"), Decimal("10"): Decimal("2")}))

    def test_a_new_supplier_also_gets_a_tier_at_one(self):
        rows = [["item_blueprint_name", "supplier_name", "min_qty", "unit_price"], ["Screw", "Acme", "100", "0.05"]]
        self.assertImported(self._import("lot_blueprints", rows, what="prices"), 1)
        self.assertEqual(self._tiers(self.screw), (0, "", {Decimal("1"): None, Decimal("100"): Decimal("0.05")}))

    def test_a_later_row_may_give_a_new_supplier_its_tier_at_one(self):
        rows = [["item_blueprint_name", "supplier_name", "min_qty", "unit_price"],
                ["Screw", "Acme", "100", "0.05"], ["Screw", "Acme", "1", "0.08"]]
        self.assertImported(self._import("lot_blueprints", rows, what="prices"), 2)
        self.assertEqual(self._tiers(self.screw)[2], {Decimal("1"): Decimal("0.08"), Decimal("100"): Decimal("0.05")})

    def test_rows_of_a_new_supplier_must_agree(self):
        rows = [["item_blueprint_name", "supplier_name", "lead_time_days", "supplier_code", "min_qty"],
                ["Sensor", "Acme", "5", "AC-1", "1"], ["Sensor", "Acme", "", "", "10"], ["Sensor", "Acme", "7", "AC-2", "20"]]
        self.assertRefused(self._import("individual_blueprints", rows, what="prices"),
                           (4, "lead_time_days", "Row 2 gives this supplier a different lead time."),
                           (4, "supplier_code", "Row 2 gives this supplier a different supplier code."))
        self.assertFalse(BlueprintSupplier.objects.exists())

    def test_prices_add_to_a_supplier_and_never_change_it(self):
        option = BlueprintSupplier.objects.create(blueprint=self.sensor, supplier=self.acme, lead_time_days=5)
        PriceTier.objects.create(blueprint_supplier=option, min_qty=1, unit_price=Decimal("2.50"))
        header = ["item_blueprint_name", "supplier_name", "lead_time_days", "supplier_code", "min_qty", "unit_price"]
        self.assertRefused(
            self._import("individual_blueprints", [header, ["Sensor", "Acme", "", "", "", "3"]], what="prices"),
            (2, "min_qty", "This supplier already has a price at this quantity."))
        self.assertRefused(
            self._import("individual_blueprints", [header, ["Sensor", "Acme", "7", "AC-1", "10", "2"]], what="prices"),
            (2, "lead_time_days", "An import cannot change the lead time of a supplier the blueprint already has. "
                                  "Leave it blank."),
            (2, "supplier_code", "An import cannot change the supplier code of a supplier the blueprint already has. "
                                 "Leave it blank."))
        self.assertEqual(self._tiers(self.sensor), (5, "", {Decimal("1"): Decimal("2.5")}))

        rows = [header, ["Sensor", "Acme", "", "", "10", "2"], ["Sensor", "Acme", "5", "", "20", "1.5"]]
        self.assertImported(self._import("individual_blueprints", rows, what="prices"), 2)
        self.assertEqual(self._tiers(self.sensor), (5, "", {Decimal("1"): Decimal("2.5"), Decimal("10"): Decimal("2"),
                                                            Decimal("20"): Decimal("1.5")}))

    def test_prices_fill_in_a_tier_without_one(self):
        option = BlueprintSupplier.objects.create(blueprint=self.sensor, supplier=self.acme, lead_time_days=5)
        for min_qty in (1, 10):
            PriceTier.objects.create(blueprint_supplier=option, min_qty=min_qty)
        header = ["item_blueprint_name", "supplier_name", "min_qty", "unit_price"]
        rows = [header, ["Sensor", "Acme", "", "2.50"], ["Sensor", "Acme", "10", "2"]]
        self.assertImported(self._import("individual_blueprints", rows, what="prices"), 2)
        filled = (5, "", {Decimal("1"): Decimal("2.5"), Decimal("10"): Decimal("2")})
        self.assertEqual(self._tiers(self.sensor), filled)
        self.assertEqual(option.price_tiers.count(), 2)

        for price in ("2.50", "3", ""):
            self.assertRefused(
                self._import("individual_blueprints", [header, ["Sensor", "Acme", "1", price]], what="prices"),
                (2, "min_qty", "This supplier already has a price at this quantity."))
        self.assertEqual(self._tiers(self.sensor), filled)

    def test_blueprint_custom_fields(self):
        rows = [["item_blueprint_name", "label", "type", "options"], ["Sensor", "Colour", "dropdown", "Red|Blue"],
                ["Sensor", "Batch", "", ""]]
        self.assertImported(self._import("individual_blueprints", rows, what="fields"), 2)
        self.sensor.refresh_from_db()
        fields = [SERIAL, {"key": "colour", "label": "Colour", "type": "dropdown", "options": ["Red", "Blue"],
                           "unique": False},
                  {"key": "batch", "label": "Batch", "type": "text", "options": [], "unique": False}]
        self.assertEqual(self.sensor.custom_fields, fields)

        rows = [["item_blueprint_name", "label", "type"], ["Sensor", "serial", "date"]]
        self.assertRefused(self._import("individual_blueprints", rows, what="fields"),
                           (2, "label", "A field with this label already exists."))
        self.sensor.refresh_from_db()
        self.assertEqual(self.sensor.custom_fields, fields)

        rows = [["item_blueprint_name", "label", "type"], ["Screw", "Batch date", "date"]]
        self.assertImported(self._import("lot_blueprints", rows, what="fields"), 1)
        self.screw.refresh_from_db()
        self.assertEqual([(f["key"], f["type"]) for f in self.screw.custom_fields], [("batch_date", "date")])

        rows = [["assembly_blueprint_name", "label", "type"], ["Kit", "Tested", "checkbox"]]
        self.assertImported(self._import("assemblyblueprint", rows, what="fields"), 1)
        self.kit.refresh_from_db()
        self.assertEqual([(f["key"], f["type"]) for f in self.kit.custom_fields], [("tested", "checkbox")])

    def test_a_custom_field_takes_only_what_its_type_reads(self):
        rows = [["label", "type", "options", "unique"], ["Grade", "", "A|B", ""], ["Tested", "checkbox", "", "true"]]
        self.assertRefused(self._import("category", rows, what="fields"),
                           (2, "options", "Only a radio or dropdown field has options."),
                           (3, "unique", "Only a text field can be unique."))

    def test_list_custom_fields(self):
        for kind in views._SCHEMA_ENTITIES:
            with self.subTest(kind=kind):
                rows = [["label", "type", "options"], ["Grade", "radio", "A|B"]]
                fields = [{"key": "grade", "label": "Grade", "type": "radio", "options": ["A", "B"], "unique": False}]
                self.assertImported(self._import(kind, rows, what="fields"), 1)
                self.assertEqual(FieldSchema.load(kind).fields, fields)
                self.assertRefused(self._import(kind, [["label", "type"], ["GRADE", "text"]], what="fields"),
                                   (2, "label", "A field with this label already exists."))
                self.assertEqual(FieldSchema.load(kind).fields, fields)

    def test_a_list_custom_field_takes_values_on_import(self):
        self._import("category", [["label", "type", "options"], ["Grade", "radio", "A|B"]], what="fields")
        self.assertImported(self._import("category", [["name", "cf_grade"], ["Bolts", "B"]]), 1)
        self.assertEqual(Category.objects.get(name="Bolts").field_values["grade"], "B")
        resp = self._import("category", [["name", "cf_grade"], ["Nuts", "C"]])
        self.assertEqual([(row, column) for row, column, _msg in self._errors(resp)], [(2, "cf_grade")])

    def test_materials(self):
        washer = ItemBlueprint.objects.create(name="Washer", tracking=ItemBlueprint.Tracking.LOT)
        rows = [["assembly_blueprint_name", "item_blueprint_name", "amount"], ["Kit", "Washer", "4"]]
        self.assertImported(self._import("assemblyblueprint", rows, what="materials"), 1)
        self.assertEqual(BlueprintMaterial.objects.get(assembly_blueprint=self.kit, item_blueprint=washer).qty, 4)

        rows = [["assembly_blueprint_name", "item_blueprint_name", "amount"], ["Kit", "Screw", "20"]]
        self.assertRefused(self._import("assemblyblueprint", rows, what="materials"),
                           (2, "item_blueprint_name", "This blueprint is already added."))
        self.assertEqual(BlueprintMaterial.objects.get(assembly_blueprint=self.kit, item_blueprint=self.screw).qty, 10)

    def test_members(self):
        rows = [["assembly_name", "item_name", "quantity"], ["Kit 1", "Sensor A", "1"], ["Kit 1", "Screw lot", "10"]]
        self.assertImported(self._import("assembly", rows, what="members"), 2)
        self.sensor_a.refresh_from_db()
        self.assertEqual(self.sensor_a.assembly, self.kit_1)
        placed = ItemPlacement.objects.filter(item=self.screw_lot, assembly=self.kit_1)
        self.assertEqual(sum(p.quantity for p in placed), Decimal("10"))

    def test_an_individual_member_is_one_unit(self):
        rows = [["assembly_name", "item_name", "quantity"], ["Kit 1", "Sensor A", "2"]]
        self.assertRefused(self._import("assembly", rows, what="members"),
                           (2, "quantity", "An individual item is one unit. Enter 1."))

    def test_missing(self):
        rows = [["assembly_name", "item_blueprint_name", "quantity"], ["Kit 1", "Sensor", "1"], ["Kit 1", "Screw", "10"]]
        self.assertImported(self._import("assembly", rows, what="missing"), 2)
        self.assertEqual(Item.objects.filter(blueprint=self.sensor, assembly=self.kit_1).count(), 1)
        placed = ItemPlacement.objects.filter(item__blueprint=self.screw, assembly=self.kit_1)
        self.assertEqual(sum(p.quantity for p in placed), Decimal("10"))

    def test_missing_creates_no_more_than_the_build_misses(self):
        rows = [["assembly_name", "item_blueprint_name", "quantity"], ["Kit 1", "Sensor", "2"]]
        self.assertRefused(self._import("assembly", rows, what="missing"),
                           (2, "quantity", "The build needs only 1 more of Sensor."))

    def _lines(self, **match):
        return InvoiceLine.objects.filter(invoice=self.invoice, **match)

    def test_invoice_new_items(self):
        rows = [["invoice_name", "item_blueprint_name", "quantity", "unit_price"], ["INV-1", "Sensor", "2", "3.50"]]
        self.assertImported(self._import("invoice", rows, what="new"), 1)
        line = self._lines(kind=InvoiceLine.Kind.NEW).get()
        self.assertEqual((line.blueprint, line.qty, line.unit_price, line.location, line.pending),
                         (self.sensor, 2, Decimal("3.5"), self.warehouse, True))

    def test_invoice_existing_item(self):
        rows = [["invoice_name", "item_name", "unit_price"], ["INV-1", "Sensor A", "4"]]
        self.assertImported(self._import("invoice", rows, what="existing"), 1)
        self.sensor_a.refresh_from_db()
        self.assertEqual(self.sensor_a.invoice, self.invoice)

    def test_invoice_lot(self):
        rows = [["invoice_name", "item_name", "quantity", "unit_price"], ["INV-1", "Screw lot", "30", "0.10"]]
        self.assertImported(self._import("invoice", rows, what="lot"), 1)
        line = self._lines(lot_item=self.screw_lot).get()
        self.assertEqual((line.qty, line.unit_price), (30, Decimal("0.1")))

    def test_a_row_adds_to_a_line_at_its_price_only(self):
        header = ["invoice_name", "item_name", "quantity", "unit_price"]
        self.assertImported(self._import("invoice", [header, ["INV-1", "Screw lot", "30", "2"]], what="lot"), 1)
        self.assertImported(self._import("invoice", [header, ["INV-1", "Screw lot", "20", "2"]], what="lot"), 1)
        resp = self._import("invoice", [header, ["INV-1", "Screw lot", "10", "3"]], what="lot")
        self.assertEqual([(row, column) for row, column, _msg in self._errors(resp)], [(2, "unit_price")])
        line = self._lines(lot_item=self.screw_lot).get()
        self.assertEqual((line.qty, line.unit_price), (50, 2))

    def test_a_sale_links_stock_that_exists_and_sends_it_to_its_place(self):
        sale = Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, partner=self.customer,
                                      assigned_location=self.site)
        rows = [["invoice_name", "item_blueprint_name", "quantity", "unit_price"], ["SALE-1", "Sensor", "1", "4"]]
        self.assertRefused(self._import("invoice", rows, what="new"),
                           (2, "invoice_name", "SALE-1: A sale only links stock that exists."))

        rows = [["invoice_name", "item_name", "unit_price"], ["SALE-1", "Sensor A", "40"]]
        self.assertImported(self._import("invoice", rows, what="existing"), 1)
        self.sensor_a.refresh_from_db()
        self.assertEqual((self.sensor_a.sale_line.invoice, self.sensor_a.assigned_location,
                          self.sensor_a.customer), (sale, self.site, self.customer))

        rows = [["invoice_name", "assembly_name", "unit_price"], ["SALE-1", "Kit 1", "900"]]
        self.assertRefused(self._import("invoice", rows, what="assembly"),
                           (2, "assembly_name", "Kit 1 is not completed."))
        Assembly.objects.filter(pk=self.kit_1.pk).update(status=Assembly.Status.COMPLETED)
        self.assertImported(self._import("invoice", rows, what="assembly"), 1)
        line = InvoiceLine.objects.get(invoice=sale, assembly_blueprint=self.kit)
        self.assertEqual((line.qty, line.unit_price, line.label), (1, 900, "Kit"))

    # The API adds its lines through the same rows, so these hold there too.
    def test_nothing_is_sold_or_invoiced_twice_or_beyond_its_stock(self):
        sale = Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, partner=self.customer,
                                      assigned_location=self.site)
        Item.objects.create(blueprint=self.sensor, name="Sensor M", assembly=self.kit_1)
        Assembly.objects.filter(pk=self.kit_1.pk).update(status=Assembly.Status.COMPLETED)
        columns = {"existing": ["item_name"], "assembly": ["assembly_name"], "lot": ["item_name", "quantity"]}

        def add(invoice, what, *cells):
            return self._import("invoice", [["invoice_name", *columns[what], "unit_price"], [invoice, *cells, "4"]], what=what)

        for what, cells, column, message in (
                ("lot", ["Screw lot", "101"], "quantity", "Only 100 on hand"),
                ("lot", ["Screw lot", "1.5"], "quantity", "Enter a whole number."),
                ("existing", ["Sensor M"], "item_name", "Sensor M is in an assembly, which is sold whole."),
                ("existing", ["Nope"], "item_name", 'There is no item "Nope".'),
                ("assembly", ["Nope"], "assembly_name", 'There is no assembly "Nope".')):
            with self.subTest(what=what, cells=cells):
                self.assertRefused(add("SALE-1", what, *cells), (2, column, message))
        self.assertFalse(sale.lines.exists())

        for invoice, what, cells, column, message in (
                ("SALE-1", "existing", ["Sensor A"], "item_name", "Sensor A is already sold."),
                ("SALE-1", "assembly", ["Kit 1"], "assembly_name", "Kit 1 is already sold."),
                ("INV-1", "existing", ["Sensor A"], "item_name", "Sensor A is already on an invoice."),
                ("INV-1", "lot", ["Screw lot", "100"], "quantity", "Only 0 pcs left to invoice")):
            with self.subTest(invoice=invoice, cells=cells):
                self.assertImported(add(invoice, what, *cells), 1)
                self.assertRefused(add(invoice, what, *cells), (2, column, message))
        self.screw_lot.refresh_from_db()
        self.assertEqual((self.screw_lot.quantity, sale.lines.count(), self._lines().count()), (100, 2, 2))

    def test_an_assembly_is_refused_on_a_purchase(self):
        rows = [["invoice_name", "assembly_name", "unit_price"], ["INV-1", "Kit 1", "900"]]
        self.assertRefused(self._import("invoice", rows, what="assembly"),
                           (2, "invoice_name", "INV-1: Only a sale links assemblies."))

    def test_an_individual_item_is_refused_by_the_lot_template(self):
        rows = [["invoice_name", "item_name", "quantity", "unit_price"], ["INV-1", "Sensor A", "1", "4"]]
        resp = self._import("invoice", rows, what="lot")
        self.assertEqual([(row, column) for row, column, _msg in self._errors(resp)], [(2, "item_name")])
        self.assertFalse(self._lines().exists())

    def _nonstock(self, price, description="Cable ties"):
        rows = [["invoice_name", "description", "quantity", "unit_price"], ["INV-1", description, "1", price]]
        self.assertImported(self._import("invoice", rows, what="nonstock"), 1)

    def test_invoice_nonstock(self):
        self._nonstock("5")
        line = self._lines(kind=InvoiceLine.Kind.NONSTOCK).get()
        self.assertEqual((line.text, line.qty, line.unit_price), ("Cable ties", 1, 5))

    # {kind: (unit_price, vat_rate)} of the invoice's shipping and VAT lines.
    def _charges(self):
        return {line.kind: (line.unit_price, line.vat_rate)
                for line in self._lines(kind__in=[InvoiceLine.Kind.SHIPPING, InvoiceLine.Kind.VAT])}

    def _vat_shipping(self, *rows):
        return self._import("invoice", [["invoice_name", "vat", "shipping"], *rows], what="vat_shipping")

    def test_the_vat_shipping_template(self):
        resp = self.client.get(f"{_route('invoice')}?template=1&what=vat_shipping")
        self.assertEqual(next(csv.reader(io.StringIO(resp.content.decode("utf-8-sig")))),
                         ["invoice_name", "vat", "shipping"])

    def test_a_vat_amount_and_shipping(self):
        self.assertImported(self._vat_shipping(["INV-1", "20,50", "12.50"]), 1)
        self.assertEqual(self._charges(), {InvoiceLine.Kind.SHIPPING: (Decimal("12.5"), None),
                                           InvoiceLine.Kind.VAT: (Decimal("20.5"), None)})

    def test_a_vat_rate_follows_the_goods_and_shipping(self):
        self._nonstock("100")
        self.assertImported(self._vat_shipping(["INV-1", "20 %", "10"]), 1)
        self.assertEqual(self._charges()[InvoiceLine.Kind.VAT], (Decimal("22"), Decimal("20")))
        self._nonstock("50", "Labels")
        self.assertEqual(self._charges()[InvoiceLine.Kind.VAT], (Decimal("32"), Decimal("20")))

    def test_a_row_may_give_either_one(self):
        self.assertImported(self._vat_shipping(["INV-1", "", "5"], ["inv-1", "19%", ""]), 2)
        self.assertEqual(self._charges(), {InvoiceLine.Kind.SHIPPING: (Decimal("5"), None),
                                           InvoiceLine.Kind.VAT: (Decimal("0.95"), Decimal("19"))})

    def test_a_row_must_give_vat_or_shipping(self):
        self.assertRefused(self._vat_shipping(["INV-1", "", ""]), (2, None, "Enter shipping or VAT."))

    def test_the_vat_cell_reads_what_excel_writes(self):
        for text, expected in (("20", (Decimal("20"), None)), ("20,50", (Decimal("20.5"), None)),
                               ("1 234,50", (Decimal("1234.5"), None)), ("20%", (None, Decimal("20"))),
                               ("20 %", (None, Decimal("20"))), ("20,5\xa0%", (None, Decimal("20.5"))),
                               ("0%", (None, Decimal("0")))):
            with self.subTest(text=text):
                form = InvoiceItemForm({"invoice": self.invoice.pk, "vat": text})
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["vat"], expected)

    def test_a_vat_cell_it_cannot_read_is_refused(self):
        for text, msg in (("twenty", "Enter a VAT amount, or a rate such as 20%."),
                          ("-5", "Enter a VAT amount, or a rate such as 20%."),
                          ("%", "Enter a VAT amount, or a rate such as 20%."),
                          ("120 %", "Enter a VAT rate from 0 to 100 %")):
            with self.subTest(text=text):
                self.assertRefused(self._vat_shipping(["INV-1", text, "5"]), (2, "vat", msg))
        self.assertEqual(self._charges(), {})

    def test_an_invoice_holds_one_shipping_and_one_vat(self):
        self.assertImported(self._vat_shipping(["INV-1", "20%", "10"]), 1)
        self.assertRefused(self._vat_shipping(["INV-1", "5", "3"]),
                           (2, "shipping", "Already has shipping"), (2, "vat", "Already has VAT"))

        Invoice.objects.create(name="INV-2", partner=self.acme)
        self.assertRefused(self._vat_shipping(["INV-2", "", "10"], ["INV-2", "", "3"]),
                           (3, "shipping", "Already has shipping"))
        self.assertFalse(InvoiceLine.objects.filter(invoice__name="INV-2").exists())

    def test_checklist(self):
        rows = [["maintenance_name", "text", "done"], ["Service 1", "Check fuses", "true"], ["Service 1", "Clean filter", ""]]
        self.assertImported(self._import("maintenance", rows, what="checklist"), 2)
        self.service.refresh_from_db()
        self.assertEqual(self.service.checklist, [{"text": "Check fuses", "done": True},
                                                  {"text": "Clean filter", "done": False}])

        rows = [["maintenance_name", "text", "done"], ["Service 1", "clean filter", "true"]]
        self.assertRefused(self._import("maintenance", rows, what="checklist"),
                           (2, "text", "This text is already on the checklist."))
        self.service.refresh_from_db()
        self.assertEqual(self.service.checklist[1], {"text": "Clean filter", "done": False})


class ImportRuleTests(ImportTestCase):
    def test_one_bad_row_imports_nothing(self):
        resp = self._import("category", [["name"], ["Bolts"], ["bolts@example.com"], ["Nuts"]])
        self.assertRefused(resp, (3, "name", "A name cannot be an email address."))
        self.assertFalse(Category.objects.filter(name__in=["Bolts", "Nuts"]).exists())

    def test_every_problem_is_reported_in_one_pass(self):
        resp = self._import("category", [["name"], ["a@example.com"], ["Bolts"], ["b@example.com"]])
        self.assertEqual([row for row, _column, _msg in self._errors(resp)], [2, 4])

    def test_a_name_twice_in_one_file_is_refused(self):
        self.assertRefused(self._import("category", [["name"], ["Bolts"], ["BOLTS"]]),
                           (3, "name", "Row 2 already has this name."))

    def test_a_name_already_in_use_is_refused(self):
        resp = self._import("category", [["name"], ["parts"]])
        self.assertEqual([(row, column) for row, column, _msg in self._errors(resp)], [(2, "name")])
        self.assertEqual(Category.objects.count(), 1)

        # An unnamed item goes by a generated name, which would otherwise read as the page's own guess for a new one.
        shown = Item.objects.create(blueprint=self.sensor, assigned_location=self.warehouse).display_name
        self.assertRefused(self._import("individual", [["item_blueprint_name", "name"], ["Sensor", shown]]),
                           (2, "name", "Another item already uses this name."))

    def test_columns_are_checked_before_any_row(self):
        resp = self._import("category", [["note", "colour"], ["x", "y"]])
        self.assertRefused(resp, (1, "colour", "Unknown column. The template lists the columns this import takes."),
                           (1, "name", "This column is required."))

    def test_a_unique_custom_field_is_unique_within_the_file(self):
        rows = [["item_blueprint_name", "name", "cf_serial"], ["Sensor", "Sensor B", "SN-1"], ["Sensor", "Sensor C", "sn-1"]]
        self.assertRefused(self._import("individual", rows),
                           (3, "cf_serial", "Another row of this blueprint already uses this value."))

    def test_a_lot_goes_to_a_warehouse_location(self):
        rows = [["item_blueprint_name", "quantity", "assigned_to"], ["Screw", "5", "alice@example.com"]]
        self.assertRefused(self._import("lot", rows), (2, "assigned_to", "A lot goes to a warehouse location, not a user."))

    def test_a_due_date_needs_a_user_or_a_site(self):
        rows = [["item_blueprint_name", "assigned_to", "due_date"], ["Sensor", "Main Warehouse", "2027-01-31"]]
        self.assertRefused(self._import("individual", rows), (2, None, "Fill due_date only on a row assigned to a user "
                                                                       "or a non-warehouse location."))

    def test_completed_on_only_when_done(self):
        rows = [["serviced", "maintainer", "status", "completed_on"], ["Kit 1", "Acme", "planned", "2026-11-01"]]
        self.assertRefused(self._import("maintenance", rows),
                           (2, None, "Fill completed_on only on a row whose status is done."))

    def test_an_invoice_names_the_partner_of_its_type_only(self):
        header = ["name", "type", "supplier_name", "customer_name"]
        for row, error in ((["INV-2", "sale", "Acme", "Customer"],
                            (2, None, "Fill supplier_name only on a row whose type is purchase.")),
                           (["INV-2", "", "Acme", "Customer"],
                            (2, None, "Fill customer_name only on a row whose type is sale.")),
                           (["INV-2", "sale", "", ""], (2, "customer_name", "Choose a customer.")),
                           (["INV-2", "purchase", "", ""], (2, "supplier_name", "Choose a supplier."))):
            with self.subTest(row=row):
                self.assertRefused(self._import("invoice", [header, row]), error)

    def test_a_reference_must_exist(self):
        rows = [["item_blueprint_name", "assigned_to"], ["Sensor", "Nowhere"]]
        resp = self._import("individual", rows)
        self.assertEqual([(row, column) for row, column, _msg in self._errors(resp)], [(2, "assigned_to")])

    def test_a_viewer_cannot_import(self):
        viewer = User.objects.create_user(email="viewer@example.com", perm_categories=Level.VIEW)
        self.client.force_login(viewer)
        resp = self._import("category", [["name"], ["Bolts"]])
        self.assertNotEqual(resp.status_code, 200)
        self.assertFalse(Category.objects.filter(name="Bolts").exists())

    def test_what_excel_saves_in_a_slovak_locale(self):
        raw = "name;note\r\nŠróby;Ľahké\r\n".encode("cp1250")
        self.assertImported(self._import("category", raw=raw), 1)
        self.assertEqual(Category.objects.get(name="Šróby").note, "Ľahké")


class CsvReadTests(SimpleTestCase):
    def _read(self, data):
        raw = data if isinstance(data, bytes) else data.encode()
        return csv_import.read(SimpleUploadedFile("a.csv", raw))

    def assertUnreadable(self, data, message):
        with self.assertRaisesMessage(csv_import.CsvError, message):
            self._read(data)

    def test_separators_and_encodings(self):
        expected = (["name", "note"], [(2, {"name": "Šróby", "note": "a"})])
        for raw in ("name,note\nŠróby,a".encode(), "name;note\r\nŠróby;a".encode("cp1250"),
                    "﻿name\tnote\nŠróby\ta".encode(), "Name,NOTE\nŠróby,a".encode()):
            with self.subTest(raw=raw):
                self.assertEqual(self._read(raw), expected)

    def test_blank_rows_are_skipped_but_keep_their_number(self):
        self.assertEqual(self._read("name\n\n,\nA\n")[1], [(4, {"name": "A"})])

    def test_an_exported_file_reads_back_cell_for_cell(self):
        rows = [["name", "note"], ["=1+1", "-5"], ["@home", "+x"], ["-1 234,50", "plain"]]
        self.assertEqual(self._read(export.rows_text(rows).encode())[1],
                         [(n, dict(zip(rows[0], row))) for n, row in enumerate(rows[1:], start=2)])

    def test_files_it_refuses(self):
        self.assertUnreadable(b"", "The file is empty.")
        self.assertUnreadable("name\n", "The file has no rows under its header.")
        self.assertUnreadable("name,Name\nA,B", "Two columns have the same name.")
        self.assertUnreadable("name\nA,B", "Row 2 has more cells than the header has columns.")
        self.assertUnreadable("name,\nA,B", "Row 2 has a value in a column with no name.")
        self.assertUnreadable(b"\x81\x83\x88", "The file is not text.")
        self.assertUnreadable("name\n" + "a\n" * (csv_import.MAX_ROWS + 1), "Import at most 2000 at a time.")
        self.assertUnreadable(b"x" * (csv_import.MAX_BYTES + 1), "The file is larger than 5 MB.")

    def test_trailing_empty_cells_are_allowed(self):
        self.assertEqual(self._read("name\nA,,")[1], [(2, {"name": "A"})])

    def test_cell_formats(self):
        self.assertEqual(csv_import.decimal("1 234,50"), "1234.50")
        self.assertEqual(csv_import.decimal("2,5"), "2.5")
        self.assertEqual(csv_import.decimal("1,234.50"), "1,234.50")
        self.assertEqual([csv_import.boolean(t) for t in ("TRUE", "false", "")], [True, False, False])
        with self.assertRaises(ValueError):
            csv_import.boolean("yes")
        self.assertEqual(csv_import.split(" a | b ||c"), ["a", "b", "c"])
