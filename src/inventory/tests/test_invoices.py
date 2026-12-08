# ---------------------------------------------------------------------------
# Invoice types: a sale names a customer, holds no stock lines, and is summed apart from purchases.
# And the list's No file or image filter, which the Overview's invoice event opens.
# ---------------------------------------------------------------------------
from decimal import Decimal

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import Attachment
from inventory import views
from inventory.models import Customer, Invoice, InvoiceLine, Item, ItemBlueprint, Location, Partner


class InvoiceTypeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")
        cls.acme = Partner.objects.create(name="Acme", role=Partner.Role.BOTH)
        cls.customer = Customer.objects.create(name="Customer")
        cls.sensor = Item.objects.create(blueprint=ItemBlueprint.objects.create(name="Sensor"), name="Sensor A",
                                         assigned_location=Location.objects.create(name="Main Warehouse"))

    def setUp(self):
        self.client.force_login(self.admin)

    def _form(self, **data):
        return {"name": "", "type": "purchase", "supplier": "", "customer": "", "date": "2026-12-01",
                "payment": "unpaid", "delivery": "ordered", "note": "", **data}

    def _add_line(self, invoice, **data):
        return self.client.post(reverse("inventory:invoice_add_line", args=[invoice.pk]), data)

    def test_a_sale_names_its_customer_and_keeps_no_supplier(self):
        self.client.post(reverse("inventory:invoice_create"), self._form(
            name="SALE-1", type="sale", supplier=self.acme.pk, customer=self.customer.pk))
        sale = Invoice.objects.get(name="SALE-1")
        self.assertEqual((sale.type, sale.customer, sale.supplier), ("sale", self.customer, None))

    def test_each_type_needs_its_own_partner(self):
        for kind, field, msg in (("purchase", "supplier", "Choose a supplier."),
                                 ("sale", "customer", "Choose a customer.")):
            with self.subTest(kind=kind):
                resp = self.client.post(reverse("inventory:invoice_create"), self._form(name="X", type=kind))
                self.assertEqual(resp.context["form"].errors[field], [msg])
        self.assertFalse(Invoice.objects.exists())

    def test_a_purchase_with_stock_lines_stays_a_purchase(self):
        inv = Invoice.objects.create(name="INV-1", supplier=self.acme)
        self._add_line(inv, kind="existing", sel=self.sensor.pk)
        resp = self.client.post(reverse("inventory:invoice_edit", args=[inv.pk]),
                                self._form(name="INV-1", type="sale", customer=self.customer.pk))
        self.assertIn("type", resp.context["form"].errors)
        inv.refresh_from_db()
        self.assertEqual((inv.type, inv.supplier), ("purchase", self.acme))

    def test_a_sale_takes_no_stock_lines(self):
        sale = Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, customer=self.customer)
        resp = self._add_line(sale, kind="existing", sel=self.sensor.pk)
        self.assertIn("A sale has only non-stock, shipping and VAT lines",
                      [str(m) for m in get_messages(resp.wsgi_request)])
        self.assertFalse(sale.lines.exists())
        self._add_line(sale, kind="nonstock", text="Repair", qty="1", unit_price="40")
        self.assertEqual(sale.lines.get().kind, InvoiceLine.Kind.NONSTOCK)
        self.assertNotContains(self.client.get(reverse("inventory:invoice_lines", args=[sale.pk])), 'id="bp-region"')

    def test_the_list_filters_the_invoices_with_no_file(self):
        filed = Invoice.objects.create(name="INV-1", supplier=self.acme)
        Invoice.objects.create(name="INV-2", supplier=self.acme)
        Attachment.objects.create(entity_type="invoice", entity_id=filed.pk, file="files/inv-1.pdf",
                                  original_name="inv-1.pdf")
        states = views._only(views._invoice_status_options(), "no_file")
        resp = self.client.get(reverse("inventory:invoice_list"), {"states": states})
        self.assertEqual([i.name for i in resp.context["page_obj"]], ["INV-2"])

    def test_the_list_sums_purchases_and_sales_apart(self):
        bought = Invoice.objects.create(name="INV-1", supplier=self.acme)
        sold = Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, customer=self.customer)
        for inv, amount in ((bought, "30"), (sold, "45")):
            InvoiceLine.objects.create(invoice=inv, kind=InvoiceLine.Kind.NONSTOCK, text="Repair", qty=1,
                                       unit_price=Decimal(amount))
        facts = views._invoice_totals(Invoice.objects.all())
        self.assertEqual([(f["label"], f["value"]) for f in facts],
                         [("Total bought (filtered)", views.price(Decimal("30"))),
                          ("Total sold (filtered)", views.price(Decimal("45")))])
        self.assertEqual(views._invoice_totals(Invoice.objects.filter(type="sale"))[0]["value"],
                         views.price(Decimal("0")))
