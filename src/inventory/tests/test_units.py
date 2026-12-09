# ---------------------------------------------------------------------------
# Unit system: a lot blueprint's Unit offers pieces, rolls and sets plus the measures of the chosen system.
# A blueprint keeps the unit it already has from the other system, and changing a unit converts nothing.
# ---------------------------------------------------------------------------
from decimal import Decimal

from django.test import TestCase

from core.models import SystemSettings
from inventory.forms import ItemBlueprintForm
from inventory.models import Item, ItemBlueprint, Location

LOT = ItemBlueprint.Tracking.LOT


def _units(form):
    return [v for v, _label in form.fields["unit"].choices]


def _use(system):
    SystemSettings.objects.update_or_create(pk=1, defaults={"unit_system": system})


class UnitSystemTests(TestCase):
    def test_the_unit_dropdown_follows_the_unit_system(self):
        self.assertEqual(_units(ItemBlueprintForm(tracking=LOT)),
                         ["pcs", "m", "cm", "mm", "kg", "g", "l", "ml", "roll", "set"])
        _use(SystemSettings.UnitSystem.IMPERIAL)
        self.assertEqual(_units(ItemBlueprintForm(tracking=LOT)),
                         ["pcs", "ft", "in", "yd", "lb", "oz", "gal", "fl oz", "roll", "set"])

    def test_a_blueprint_keeps_its_unit_from_the_other_system(self):
        cable = ItemBlueprint.objects.create(name="Cable", tracking=LOT, unit="m")
        _use(SystemSettings.UnitSystem.IMPERIAL)
        self.assertEqual(_units(ItemBlueprintForm(instance=cable, tracking=LOT)),
                         ["pcs", "m", "ft", "in", "yd", "lb", "oz", "gal", "fl oz", "roll", "set"])
        cable.refresh_from_db()
        self.assertEqual(cable.unit, "m")
        rope = ItemBlueprintForm({"name": "Rope", "tracking": LOT, "unit": "m"}, tracking=LOT)
        self.assertIn("unit", rope.errors)

    def test_a_unit_in_use_changes_without_converting(self):
        cable = ItemBlueprint.objects.create(name="Cable", tracking=LOT, unit="m")
        lot = Item.objects.create(blueprint=cable, quantity=Decimal("6.5"),
                                  assigned_location=Location.objects.create(name="Store"))
        form = ItemBlueprintForm({"name": "Cable", "tracking": LOT, "unit": "cm"}, instance=cable, tracking=LOT)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        lot.refresh_from_db()
        self.assertEqual((ItemBlueprint.objects.get(pk=cable.pk).unit, lot.quantity), ("cm", Decimal("6.5")))
        pieces = ItemBlueprintForm({"name": "Cable", "tracking": LOT, "unit": "pcs"}, instance=cable, tracking=LOT)
        self.assertEqual(pieces.errors["unit"],
                         ['"pcs" is counted in whole numbers, but this blueprint has amounts with decimals.'])
