# ---------------------------------------------------------------------------
# Saving on the pages that share it with the API: items, assemblies, maintenance, suppliers, files and pictures.
# Posted as the browser posts them; test_api runs the same code from its side.
# ---------------------------------------------------------------------------
import io
import json

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from core.models import ActivityLog, Attachment, GalleryImage
from inventory.models import BlueprintSupplier, Item

from .test_import import ImportTestCase, LocalMediaMixin, _toasts


class SavingTests(LocalMediaMixin, ImportTestCase):
    def _post(self, route, data, pk=None, status=302):
        resp = self.client.post(reverse(f"inventory:{route}", args=[pk] if pk else None), data)
        self.assertEqual(resp.status_code, status)
        return resp

    def _history(self, obj):
        rows = ActivityLog.objects.filter(entity_type=obj._meta.model_name, entity_id=obj.pk).order_by("id")
        return [(row.message, row.params.get("fields") or row.params.get("state")) for row in rows]

    def test_an_item(self):
        made = {"blueprint": self.sensor.pk, "name": "Sensor B", "assign_mode": "user", "assigned_user": self.alice.pk,
                "due_date": "2027-02-01", "field_values_json": '{"serial": "SN-1"}'}
        self._post("individual_item_create", made)
        item = Item.objects.get(name="Sensor B")
        self.assertEqual((item.assigned_user, item.assigned_location, item.due_date.isoformat(), item.field_values),
                         (self.alice, None, "2027-02-01", {"serial": "SN-1"}))

        resp = self._post("individual_item_create", {**made, "name": "Sensor C", "field_values_json": '{"serial": "sn-1"}'},
                          status=200)
        self.assertEqual(resp.context["field_values_data"], {"serial": "sn-1"})
        self.assertFalse(Item.objects.filter(name="Sensor C").exists())

        self._post("item_edit", {"name": "Sensor B", "assign_mode": "location", "assigned_location": self.site.pk,
                                 "faulty": "on", "note": "Bent", "field_values_json": '{"serial": "SN-2"}'}, item.pk)
        item.refresh_from_db()
        self.assertEqual((item.blueprint, item.assigned_user, item.assigned_location, item.faulty, item.note,
                          item.field_values),
                         (self.sensor, None, self.site, True, "Bent", {"serial": "SN-2"}))
        self.assertEqual(self._history(item), [("created_at", None), ("edited", ["Note", "Serial"]), ("assigned", None)])

    def test_several_items_at_once(self):
        self._post("individual_item_create", {
            "blueprint": self.sensor.pk, "assign_mode": "location", "assigned_location": self.warehouse.pk,
            "create_multiple": "on", "create_count": "3", "note": "Spare"})
        self.assertEqual([item.assigned_location for item in Item.objects.filter(note="Spare")], [self.warehouse] * 3)

    def test_an_assembly(self):
        self.kit.custom_fields = [{"key": "colour", "label": "Colour", "type": "text", "options": [], "unique": False}]
        self.kit.save()
        self._post("assembly_edit", {"name": "Kit A", "status": "in_progress", "assign_mode": "location",
                                     "assigned_location": self.site.pk, "field_values_json": '{"colour": "Red"}'},
                   self.kit_1.pk)
        self.kit_1.refresh_from_db()
        self.assertEqual((self.kit_1.name, self.kit_1.status, self.kit_1.assigned_location, self.kit_1.field_values),
                         ("Kit A", "in_progress", self.site, {"colour": "Red"}))
        self.assertEqual(self._history(self.kit_1), [("edited", ["Name", "Colour"]), ("assigned", None)])

    def test_maintenance_moved_to_another_unit_is_logged_on_both(self):
        self._post("maintenance_edit", {
            "name": "Service 1", "target_mode": "item", "serviced_item": self.sensor_a.pk, "status": "done",
            "completed_on": "2026-12-05", "maintainer": "partner", "maintainer_partner": self.acme.pk}, self.service.pk)
        self.service.refresh_from_db()
        self.assertEqual((self.service.target, self.service.status, self.service.completed_on.isoformat(),
                          self.service.maintainer_partner), (self.sensor_a, "done", "2026-12-05", self.acme))
        self.assertEqual([message for message, _fields in self._history(self.kit_1)], ["unit_moved_away"])
        self.assertEqual([message for message, _fields in self._history(self.sensor_a)], ["unit_moved_here", "unit_edited"])

    def test_suppliers_and_pricing(self):
        def save(*tiers, status=302, **fields):
            row = {"supplier": self.acme.pk, "lead_time_days": "5", "supplier_code": "AC-1", **fields,
                   "tiers": [{"min_qty": n, "unit_price": price} for n, price in tiers]}
            return self._post("item_blueprint_suppliers", {"suppliers_json": json.dumps([row])}, self.sensor.pk, status)

        def saved():
            option = BlueprintSupplier.objects.get(blueprint=self.sensor)
            return (option.supplier, option.lead_time_days, option.supplier_code,
                    [(int(t.min_qty), t.unit_price) for t in option.price_tiers.all()])

        save(("1", "2.5"), ("10", "2"))
        self.assertEqual(saved(), (self.acme, 5, "AC-1", [(1, 2.5), (10, 2)]))

        # A refused save shows what was typed and changes nothing.
        resp = save(("1", "3"), ("10", "2"), ("10", "1"), status=200)
        self.assertTrue(resp.context["suppliers_data"][0]["tiers"][2]["errors"]["min_qty"])
        self.assertEqual(saved(), (self.acme, 5, "AC-1", [(1, 2.5), (10, 2)]))

        option = BlueprintSupplier.objects.get(blueprint=self.sensor)
        self._post("item_blueprint_suppliers", {"suppliers_json": json.dumps([{
            "id": option.pk, "supplier": self.acme.pk, "tiers": [{"min_qty": "1", "unit_price": "3"}]}])}, self.sensor.pk)
        self.assertEqual(saved()[3], [(1, 3)])
        self.assertEqual(self._history(self.sensor), [("edited", ["Suppliers & pricing"])] * 2)

    def test_files_and_pictures(self):
        buf = io.BytesIO()
        Image.new("RGB", (40, 30), "red").save(buf, "PNG")
        resp = self._post("invoice_files_upload", {"note": "Original", "files": [
            SimpleUploadedFile("a.pdf", b"%PDF"), SimpleUploadedFile("b.pdf", b"%PDF"), SimpleUploadedFile("c.exe", b"MZ")]},
            self.invoice.pk, status=200)
        self.assertEqual([(row.original_name, row.note, row.entity_id) for row in Attachment.objects.order_by("id")],
                         [("a.pdf", "Original", self.invoice.pk), ("b.pdf", "Original", self.invoice.pk)])
        self.assertIn("2 files uploaded", _toasts(resp))
        self.assertEqual(len(_toasts(resp)), 2)

        self._post("item_gallery_upload", {"files": [
            SimpleUploadedFile("a.png", buf.getvalue()), SimpleUploadedFile("b.png", b"not a picture")]},
            self.sensor_a.pk, status=200)
        self.assertEqual([row.original_name for row in GalleryImage.objects.all()], ["a.png"])
