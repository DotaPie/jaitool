# ---------------------------------------------------------------------------
# Gallery rules: where a picture is stored, what may be uploaded, and how big its tile is.
# The size limits come from attachments.py: they belong to an upload, not to one tab.
# ---------------------------------------------------------------------------
import os

from django.utils.translation import gettext as _

from core.attachments import MAX_FILE_BYTES, MAX_FILES, msg_too_big, msg_too_many  # noqa: F401

THUMB_MAX = 300  # the tile size

# What Pillow can open: .svg and .heic could never have a thumbnail.
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tif", ".tiff"}


def extension(name):
    return os.path.splitext(name or "")[1].lower()


# Module-level: a migration serialises upload_to by reference.
def gallery_path(instance, filename):
    return f"images/{instance.entity_type}/{instance.entity_id}/gallery/{filename}"


def thumb_path(instance, filename):
    return gallery_path(instance, filename)


def msg_not_image(name):
    return _("%(name)s is not an image") % {"name": name}


def rejection(name, size):
    if extension(name) not in ALLOWED_EXTS:
        return msg_not_image(name)
    if size > MAX_FILE_BYTES:
        return msg_too_big(name)
    return None


# Only {name} is left open: a static .js file has no gettext.
def client_rules():
    return {
        "max_files": MAX_FILES,
        "max_bytes": MAX_FILE_BYTES,
        "allowed": sorted(ALLOWED_EXTS),
        "not_image_msg": msg_not_image("{name}"),
        "too_big_msg": msg_too_big("{name}"),
        "too_many_msg": msg_too_many(),
    }
