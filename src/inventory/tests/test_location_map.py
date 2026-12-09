# ---------------------------------------------------------------------------
# The location map's corner box shows only what placed the pin: the coordinates, else the address.
# ---------------------------------------------------------------------------
from decimal import Decimal
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from inventory import geocoding
from inventory.models import Location


@override_settings(MAP_GEOCODING=True)
class LocationMapTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser(email="admin@example.com",
                                                              password="Admin-test-12345"))

    def _map(self, **coords):
        loc = Location.objects.create(name="Shelf", address="Main street 1", **coords)
        return self.client.get(reverse("inventory:location_map", args=[loc.pk]))

    def test_coordinates_show_alone_and_ask_nobody(self):
        with mock.patch.object(geocoding, "_get") as asked:
            resp = self._map(latitude=Decimal("48.1"), longitude=Decimal("17.1"))
        asked.assert_not_called()
        self.assertContains(resp, "48.100000 | 17.100000")
        self.assertNotContains(resp, "Main street 1")

    def test_a_found_address_shows_alone(self):
        with mock.patch.object(geocoding, "forward", return_value=(geocoding.FOUND, (48.2, 17.2))):
            resp = self._map()
        self.assertContains(resp, "Main street 1")
        self.assertNotContains(resp, "48.200000 | 17.200000")

    def test_an_address_not_found_says_so(self):
        with mock.patch.object(geocoding, "forward", return_value=(geocoding.MISSING, None)):
            resp = self._map()
        self.assertContains(resp, "Address not found")
        self.assertNotContains(resp, "Main street 1")
