# ---------------------------------------------------------------------------
# Makes sure new items have a default location: the "Default warehouse", created if missing.
# ---------------------------------------------------------------------------
from django.core.management.base import BaseCommand

from core.models import SystemSettings
from inventory.models import Location


class Command(BaseCommand):
    help = "Ensure a 'Default warehouse' exists and is set as the system default for new items."

    def handle(self, *args, **options):
        settings_obj = SystemSettings.load()
        if settings_obj.default_item_location_id and Location.objects.filter(
            pk=settings_obj.default_item_location_id
        ).exists():
            self.stdout.write("Default location already set, nothing to do.")
            return

        loc = Location.objects.filter(name__iexact="Default warehouse").first()
        if loc is None:
            loc = Location.objects.create(name="Default warehouse")
        settings_obj.default_item_location = loc
        settings_obj.save()
        self.stdout.write(self.style.SUCCESS("Ensured Default warehouse."))
