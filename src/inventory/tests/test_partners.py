# ---------------------------------------------------------------------------
# Partner roles: Supplier, Manufacturer and Customer, each ticked on its own, at least one.
# A role still in use cannot be unticked, and the list's buttons narrow it to one role.
# ---------------------------------------------------------------------------
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.models import ActivityLog
from inventory.models import Invoice, Partner


class PartnerRoleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345")
        cls.acme = Partner.objects.create(name="Acme", is_manufacturer=True)
        cls.globex = Partner.objects.create(name="Globex", is_customer=True)
        cls.initech = Partner.objects.create(name="Initech", is_supplier=False, is_customer=True)

    def setUp(self):
        self.client.force_login(self.admin)

    def _form(self, **data):
        return {"name": "", "role": [], "note": "", **data}

    def test_each_role_is_ticked_on_its_own(self):
        self.client.post(reverse("inventory:partner_create"), self._form(name="Hooli", role=["supplier", "customer"]))
        hooli = Partner.objects.get(name="Hooli")
        self.assertEqual((hooli.is_supplier, hooli.is_manufacturer, hooli.is_customer), (True, False, True))
        self.assertEqual(hooli.role, ["supplier", "customer"])

    def test_a_partner_needs_a_role(self):
        resp = self.client.post(reverse("inventory:partner_create"), self._form(name="Hooli"))
        self.assertIn("role", resp.context["form"].errors)
        self.assertFalse(Partner.objects.filter(name="Hooli").exists())

    def test_a_role_in_use_stays_ticked(self):
        Invoice.objects.create(name="SALE-1", type=Invoice.Type.SALE, partner=self.initech)
        url = reverse("inventory:partner_edit", args=[self.initech.pk])
        resp = self.client.post(url, self._form(name="Initech", role=["supplier"]))
        self.assertEqual(resp.context["form"].errors["role"],
                         ["Items, assemblies or sale invoices still use it as a customer. Remove it there first."])
        self.client.post(url, self._form(name="Initech", role=["supplier", "customer"]))
        self.initech.refresh_from_db()
        self.assertTrue(self.initech.is_supplier)
        row = ActivityLog.objects.get(entity_type="partner", entity_id=self.initech.pk)
        self.assertEqual(row.params["fields"], ["Role"])

    def test_a_role_button_shows_every_partner_with_that_role(self):
        resp = self.client.get(reverse("inventory:partner_list"), {"states": "customer"})
        self.assertEqual(sorted(p.name for p in resp.context["page_obj"]), ["Globex", "Initech"])
        self.assertEqual([b["label"] for b in resp.context["bar"]["buttons"]],
                         ["Partners", "Supplier", "Manufacturer", "Customer"])
