# ---------------------------------------------------------------------------
# First run: the setup token, whether the wizard is still owed, and writing its answers.
# Owed until the first account exists, so the wizard is the only way the first admin is made.
# ---------------------------------------------------------------------------
import secrets

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.utils.translation import gettext as _

from inventory.models import Location

from .models import SystemSettings

# Must match what bootstrap_default_location creates, or apply adds a second warehouse instead of renaming it.
DEFAULT_LOCATION_NAME = "Default warehouse"

# Holds two Finish presses apart, which would otherwise both create an account.
LOCK_KEY = 0x50442D53


# One finished sentence, safe to show on the Finish page.
class SetupError(Exception):
    pass


def token():
    return settings.SETUP_TOKEN


def token_ok(given):
    wanted = token()

    # The bool matters: with SETUP_TOKEN unset, an empty POST would otherwise compare equal.
    return bool(wanted) and secrets.compare_digest((given or "").strip(), wanted)


def needed():
    return not get_user_model().objects.exists()


# Never the password: this goes into the log.
def database_label():
    db = settings.DATABASES["default"]
    return "%s@%s:%s/%s" % (db.get("USER", ""), db.get("HOST", ""), db.get("PORT", ""),
                            db.get("NAME", ""))


# The seeded "Default warehouse" is renamed, not joined by a second, but only on a fresh install.
def _location(name):
    name = (name or "").strip() or DEFAULT_LOCATION_NAME
    taken = Location.objects.filter(name=name).first()
    if taken is not None:
        return taken
    seeded = list(Location.objects.all()[:2])
    if len(seeded) == 1 and seeded[0].name == DEFAULT_LOCATION_NAME:
        seeded[0].name = name
        seeded[0].save()
        return seeded[0]
    return Location.objects.create(name=name)


# Pages are (title, form class, answers): each form writes only its own fields onto the one row.
def apply(admin, pages):
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [LOCK_KEY])
        if not needed():
            raise SetupError(_("Setup has already been finished, in another window."))

        # A fresh row, not load(): the seeded one holds each column's migration default, not today's.
        settings_obj = SystemSettings(pk=1)
        location = ""
        for title, form_class, values in pages:
            form = form_class(data=values, instance=settings_obj)
            if not form.is_valid():
                raise SetupError(_("Check the %(page)s page: %(errors)s")
                                 % {"page": title, "errors": form.errors.as_text()})
            settings_obj = form.save(commit=False)
            location = form.cleaned_data.get("location_name") or location
        settings_obj.default_item_location = _location(location)
        settings_obj.save()

        user = get_user_model()(email=admin["email"], first_name=admin["first_name"],
                                last_name=admin["last_name"], is_staff=True, is_superuser=True)

        # Assigned, not set_password: the admin page already hashed it.
        user.password = admin["password_hash"]
        user.save()
