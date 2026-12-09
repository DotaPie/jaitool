# ---------------------------------------------------------------------------
# Invoice types: a sale names a customer, sends the stock it links to its Assign to, and is summed apart.
# And the list's No file or image filter, which the Overview's invoice event opens.
# ---------------------------------------------------------------------------
from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from accounts import perms
from accounts.models import User
from core.models import Attachment
from inventory import views
from inventory.models import Assembly, AssemblyBlueprint, Invoice, InvoiceLine, Item, ItemBlueprint, Location, Partner


def _toasts(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


class InvoiceTypeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")
        cls.acme = Partner.objects.create(name="Acme", is_manufacturer=True)
        cls.customer = Partner.objects.create(name="Customer", is_supplier=False, is_customer=True)
        cls.warehouse = Location.objects.create(name="Main Warehouse")
        cls.site = Location.objects.create(name="Customer site", warehouse=False)
        cls.sensor_bp = ItemBlueprint.objects.create(name="Sensor")
        cls.sensor = Item.objects.create(blueprint=cls.sensor_bp, name="Sensor A", assigned_location=cls.warehouse)
        cls.screw = Item.objects.create(blueprint=ItemBlueprint.objects.create(
            name="Screw", tracking=ItemBlueprint.Tracking.LOT), name="Screw lot", quantity=Decimal("100"),
            assigned_location=cls.warehouse)
        cls.kit = AssemblyBlueprint.objects.create(name="Kit")

    def setUp(self):
        self.client.force_login(self.admin)

    def _form(self, **data):
        return {"name": "", "type": "purchase", "supplier": "", "customer": "", "date": "2026-12-01",
                "payment": "unpaid", "delivery": "ordered", "note": "", **data}

    def _add_line(self, invoice, **data):
        return self.client.post(reverse("inventory:invoice_add_line", args=[invoice.pk]), data)

    def _sale(self, place=True):
        return Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, partner=self.customer,
                                      assigned_location=self.site if place else None)

    def _kit(self, name, status=Assembly.Status.COMPLETED):
        return Assembly.objects.create(blueprint=self.kit, name=name, assigned_location=self.warehouse,
                                       status=status)

    def test_a_sale_saves_its_customer_as_the_partner(self):
        self.client.post(reverse("inventory:invoice_create"), self._form(
            name="SALE-1", type="sale", supplier=self.acme.pk, customer=self.customer.pk,
            assign_mode="location", assigned_location=self.site.pk))
        sale = Invoice.objects.get(name="SALE-1")
        self.assertEqual((sale.type, sale.partner, sale.assigned_location), ("sale", self.customer, self.site))

    def test_each_picker_offers_its_role_only(self):
        for data in ({"supplier": self.customer.pk}, {"type": "sale", "customer": self.acme.pk}):
            with self.subTest(data=data):
                resp = self.client.post(reverse("inventory:invoice_create"), self._form(name="X", **data))
                self.assertIn("customer" if "customer" in data else "supplier", resp.context["form"].errors)
        self.assertFalse(Invoice.objects.exists())

    def test_each_type_needs_its_own_partner(self):
        for kind, field, msg in (("purchase", "supplier", "Choose a supplier."),
                                 ("sale", "customer", "Choose a customer.")):
            with self.subTest(kind=kind):
                resp = self.client.post(reverse("inventory:invoice_create"), self._form(name="X", type=kind))
                self.assertEqual(resp.context["form"].errors[field], [msg])
        self.assertFalse(Invoice.objects.exists())

    def test_the_type_is_locked_after_creation(self):
        inv = Invoice.objects.create(name="INV-1", partner=self.acme, assigned_location=self.site)
        self.client.post(reverse("inventory:invoice_edit", args=[inv.pk]),
                         self._form(name="INV-1", type="sale", supplier=self.acme.pk, customer=self.customer.pk))
        inv.refresh_from_db()
        self.assertEqual((inv.type, inv.partner, inv.assigned_location), ("purchase", self.acme, None))

    def test_a_sale_sends_an_item_to_its_customer_and_place(self):
        sale = self._sale()
        self._add_line(sale, kind="existing", sel=self.sensor.pk)
        line = sale.lines.get()
        self.assertEqual((line.kind, line.blueprint, line.qty, line.unit_price),
                         (InvoiceLine.Kind.EXISTING, self.sensor_bp, 1, None))
        self.sensor.refresh_from_db()
        self.assertEqual((self.sensor.sale_line, self.sensor.customer, self.sensor.assigned_location),
                         (line, self.customer, self.site))

        # As removing a purchase's line keeps its stock: what left stays where it went.
        self.client.post(reverse("inventory:invoice_remove_line", args=[sale.pk]), {"sel": line.pk})
        self.sensor.refresh_from_db()
        self.assertEqual((self.sensor.sale_line, self.sensor.customer, self.sensor.assigned_location),
                         (None, self.customer, self.site))

    def test_a_sale_needs_assign_to_for_what_moves(self):
        sale = self._sale(place=False)
        resp = self._add_line(sale, kind="existing", sel=self.sensor.pk)
        self.assertIn("Set Assign to on the Edit tab first", _toasts(resp))
        self.assertFalse(sale.lines.exists())
        self._add_line(sale, kind="lot", lot=self.screw.pk, qty="10")
        self.assertEqual(sale.lines.get().qty, 10)

    def test_a_sale_takes_an_amount_from_a_lot(self):
        sale = self._sale()
        self._add_line(sale, kind="lot", lot=self.screw.pk, qty="30")
        self.screw.refresh_from_db()
        self.assertEqual(self.screw.quantity, 70)
        self.assertEqual((sale.lines.get().lot_item, sale.lines.get().qty), (self.screw, 30))
        self.assertIn("Only 70 on hand", _toasts(self._add_line(sale, kind="lot", lot=self.screw.pk, qty="80")))

        # What a purchase may still invoice of the lot counts purchases only.
        self.assertEqual(views._lot_piles().get(pk=self.screw.pk).invoiced, 0)

    def test_a_sale_sells_completed_assemblies_whole_one_line_per_blueprint(self):
        sale = self._sale()
        one, building = self._kit("Kit 1"), self._kit("Kit 2", Assembly.Status.IN_PROGRESS)
        member = Item.objects.create(blueprint=self.sensor_bp, name="Sensor M", assembly=one)
        self._add_line(sale, kind="assembly", sel=[one.pk, building.pk])
        line = sale.lines.get()
        self.assertEqual((line.assembly_blueprint, line.label, line.qty), (self.kit, "Kit", 1))
        one.refresh_from_db()
        member.refresh_from_db()
        self.assertEqual((one.sale_line, one.customer, one.assigned_location), (line, self.customer, self.site))
        self.assertEqual((member.effective_assigned_location, member.effective_customer, member.sale_line),
                         (self.site, self.customer, None))

        self._add_line(sale, kind="assembly", sel=self._kit("Kit 3").pk)
        self.assertEqual(sale.lines.get().qty, 2)

        # A member is sold with its assembly, never on its own.
        self.assertFalse(views._sale_candidates("").filter(pk=member.pk).exists())

    def test_selling_takes_edit_on_what_it_moves(self):
        clerk = User(email="clerk@example.com", is_active=True, **{perms.FIELD["invoices"]: perms.Level.EDIT})
        clerk.save()
        self.client.force_login(clerk)
        sale = self._sale()
        resp = self._add_line(sale, kind="existing", sel=self.sensor.pk)
        self.assertIn(perms.needs(perms.Level.EDIT, "items"), _toasts(resp))
        resp = self._add_line(sale, kind="assembly", sel=self._kit("Kit 1").pk)
        self.assertIn(perms.needs(perms.Level.EDIT, "assemblies"), _toasts(resp))
        self.assertFalse(sale.lines.exists())

    def test_the_phone_lists_a_sale_and_sells_what_is_scanned(self):
        sale = self._sale()
        kit = self._kit("Kit 1")
        self.assertContains(self.client.get(reverse("phone_invoice_list"), {"q": str(sale.pk)}), "SALE-1")
        scan = reverse("phone_invoice_scan", args=[sale.pk])
        self.client.post(scan, {"code": str(self.sensor.pk)})
        self.client.post(scan, {"code": "https://example.com" + reverse("inventory:assembly_preview", args=[kit.pk])})
        self.assertEqual(self.client.post(scan, {"code": str(self.screw.pk)}).context["ask"]["room"], 100)
        self.client.post(scan, {"item": self.screw.pk, "amount": "5"})
        self.assertEqual(sorted(line.label for line in sale.lines.all()), ["Kit", "Screw", "Sensor"])
        self.sensor.refresh_from_db()
        kit.refresh_from_db()
        self.screw.refresh_from_db()
        self.assertEqual((self.sensor.assigned_location, kit.assigned_location, self.screw.quantity),
                         (self.site, self.site, 95))

    def test_each_type_keeps_to_its_own_add_menu(self):
        sale, purchase = self._sale(), Invoice.objects.create(name="INV-1", partner=self.acme)
        resp = self._add_line(sale, kind="new", blueprint=self.sensor_bp.pk, qty="1",
                              warehouse=self.warehouse.pk)
        self.assertIn("A sale only links stock that exists", _toasts(resp))
        resp = self._add_line(purchase, kind="assembly", sel=self._kit("Kit 1").pk)
        self.assertIn("Only a sale links assemblies", _toasts(resp))
        self.assertFalse(InvoiceLine.objects.exists())

    def test_the_list_filters_the_invoices_with_no_file(self):
        filed = Invoice.objects.create(name="INV-1", partner=self.acme)
        Invoice.objects.create(name="INV-2", partner=self.acme)
        Attachment.objects.create(entity_type="invoice", entity_id=filed.pk, file="files/inv-1.pdf",
                                  original_name="inv-1.pdf")
        states = views._only(views._invoice_status_options(), "no_file")
        resp = self.client.get(reverse("inventory:invoice_list"), {"states": states})
        self.assertEqual([i.name for i in resp.context["page_obj"]], ["INV-2"])

    def test_the_list_sums_purchases_and_sales_apart(self):
        bought = Invoice.objects.create(name="INV-1", partner=self.acme)
        sold = self._sale()
        for inv, amount in ((bought, "30"), (sold, "45")):
            InvoiceLine.objects.create(invoice=inv, kind=InvoiceLine.Kind.NONSTOCK, text="Repair", qty=1,
                                       unit_price=Decimal(amount))
        facts = views._invoice_totals(Invoice.objects.all())
        self.assertEqual([(f["label"], f["value"]) for f in facts],
                         [("Total purchased (filtered)", views.price(Decimal("30"))),
                          ("Total sold (filtered)", views.price(Decimal("45")))])
        self.assertEqual(views._invoice_totals(Invoice.objects.filter(type="sale"))[0]["value"],
                         views.price(Decimal("0")))
