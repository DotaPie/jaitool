# ---------------------------------------------------------------------------
# Every list, form and entity page opens with a 200 for a superuser.
# Entity pages and their tabs come from views.ENTITY_PAGES and views._EXTRA_TABS, so a new one is covered.
# It checks that pages render, not that what they show is right.
# ---------------------------------------------------------------------------
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from inventory import views
from inventory.models import (Assembly, AssemblyBlueprint, BlueprintMaterial, BlueprintSupplier, Category,
                              Customer, Invoice, InvoiceLine, Item, ItemBlueprint, Location, Maintenance,
                              Partner, PriceTier)

PAGES = [
    "home", "profile", "system_settings", "backups", "label_design", "label_print_form",
    "phone_home", "phone_item_list", "phone_assembly_list", "phone_assign_list", "phone_invoice_list",
    "inventory:activity_feed", "inventory:trash_list",
    "inventory:category_list", "inventory:category_create",
    "inventory:partner_list", "inventory:partner_create",
    "inventory:location_list", "inventory:location_create",
    "inventory:customer_list", "inventory:customer_create",
    "inventory:individual_item_list", "inventory:individual_item_create",
    "inventory:lot_item_list", "inventory:lot_item_create",
    "inventory:individual_blueprint_list", "inventory:lot_blueprint_list", "inventory:item_blueprint_create",
    "inventory:assembly_list", "inventory:assembly_create",
    "inventory:assembly_blueprint_list", "inventory:assembly_blueprint_create",
    "inventory:invoice_list", "inventory:invoice_create",
    "inventory:maintenance_list", "inventory:maintenance_create",
    "inventory:order_list", "inventory:assembly_order_list",
    "inventory:user_list", "inventory:user_create",
]


class PageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")
        # Coordinates and an address: the Map tab is a 404 without a place, and either alone asks the geocoder.
        location = Location.objects.create(name="Shelf", address="Main street 1", latitude=Decimal("48.1"),
                                           longitude=Decimal("17.1"))
        partner = Partner.objects.create(name="Acme", role=Partner.Role.BOTH)
        category = Category.objects.create(name="Parts")
        customer = Customer.objects.create(name="Customer")
        unit_blueprint = ItemBlueprint.objects.create(name="Sensor", category=category, manufacturer=partner)
        lot_blueprint = ItemBlueprint.objects.create(name="Screw", tracking=ItemBlueprint.Tracking.LOT)
        sourcing = BlueprintSupplier.objects.create(blueprint=unit_blueprint, supplier=partner)
        PriceTier.objects.create(blueprint_supplier=sourcing, unit_price=Decimal("2.5"))
        item = Item.objects.create(blueprint=unit_blueprint, assigned_location=location)
        lot = Item.objects.create(blueprint=lot_blueprint, quantity=Decimal("100"), assigned_location=location)
        assembly_blueprint = AssemblyBlueprint.objects.create(name="Kit")
        BlueprintMaterial.objects.create(assembly_blueprint=assembly_blueprint, item_blueprint=unit_blueprint)
        assembly = Assembly.objects.create(blueprint=assembly_blueprint, assigned_location=location,
                                           customer=customer)
        invoice = Invoice.objects.create(supplier=partner)
        InvoiceLine.objects.create(invoice=invoice, kind=InvoiceLine.Kind.EXISTING, blueprint=lot_blueprint,
                                   lot_item=lot, qty=Decimal("10"), unit_price=Decimal("0.1"))
        maintenance = Maintenance.objects.create(serviced_assembly=assembly)
        cls.rows = {
            "category": category, "partner": partner, "location": location, "customer": customer,
            "item": item, "itemblueprint": unit_blueprint, "assembly": assembly,
            "assemblyblueprint": assembly_blueprint, "invoice": invoice, "maintenance": maintenance,
            "user": cls.user,
        }
        cls.lot = lot

    def setUp(self):
        self.client.force_login(self.user)

    def urls(self):
        urls = [reverse(name) for name in PAGES]
        urls += [reverse("inventory:field_schema", args=[entity]) for entity in views._SCHEMA_ENTITIES]
        for _path, model, name in views.ENTITY_PAGES:
            pk = self.rows[model].pk
            urls += [reverse(f"inventory:{name}_{page}", args=[pk])
                     for page in ("preview", "edit", "history", "gallery", "files")]
            urls += [reverse(route, args=[pk]) for _key, _label, _icon, route in views._EXTRA_TABS.get(model, [])]
        urls += [reverse("inventory:item_preview", args=[self.lot.pk]),
                 reverse("phone_item", args=[self.rows["item"].pk]),
                 reverse("phone_item", args=[self.lot.pk]),
                 reverse("phone_assembly", args=[self.rows["assembly"].pk]),
                 reverse("phone_assign", args=[self.rows["assembly"].pk]),
                 reverse("phone_invoice", args=[self.rows["invoice"].pk])]
        return urls

    def test_every_page_loads(self):
        for url in self.urls():
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
