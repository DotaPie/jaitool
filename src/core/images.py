# ---------------------------------------------------------------------------
# Derivatives for an uploaded picture: a square display copy (-lg) and a square thumbnail (-sm).
# The thumbnail is found by convention from the stored name, so rendering never asks the store.
# A name not ending in -lg predates derivatives and falls back to the one file it has.
# The original is never stored.
# Also what may be decoded at all: the formats, the pixel count and, for a picker upload, the bytes.
# ---------------------------------------------------------------------------

import os
import warnings
from io import BytesIO
from uuid import uuid4

from django import forms
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import gettext as _
from PIL import Image, ImageOps

from . import media
from .attachments import MAX_FILE_BYTES

DISPLAY_MAX = 1024  # a 320px preview at 3x
THUMB_PX = 160  # the form's 72px row at 2x
JPEG_QUALITY = 85

DISPLAY_SUFFIX = "-lg"
THUMB_SUFFIX = "-sm"

FORMATS = ("JPEG", "PNG", "GIF", "WEBP", "BMP", "TIFF")

# Above the largest common camera sensor (61 MP), and about 200 MB once decoded.
MAX_PIXELS = 64_000_000

# Security: process-wide, so Django's ImageField check also refuses a decompression bomb at open.
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
warnings.simplefilter("error", Image.DecompressionBombWarning)


# Raised in save(), below form validation: a caller that skips the form must call readable first.
class UnreadableImage(Exception):
    pass


def _load(fileobj):
    if getattr(fileobj, "closed", False) and hasattr(fileobj, "open"):
        fileobj.open("rb")
    try:
        fileobj.seek(0)
    except (AttributeError, ValueError, OSError):
        pass

    # Read into memory: a mass edit reuses one upload, and by the second row its stream is spent.
    try:
        img = Image.open(BytesIO(fileobj.read()), formats=FORMATS)
        img.load()
    except Exception as exc:  # Pillow raises a whole family
        raise UnreadableImage(str(exc)) from exc
    return ImageOps.exif_transpose(img) or img


def readable(fileobj):
    try:
        _load(fileobj)
    except UnreadableImage:
        return False
    return True


# Security: Django's ImageField opened the upload with every format Pillow knows, so the format is checked here.
class ImageUploadMixin:
    def clean_image(self):
        image = self.cleaned_data.get("image")
        if isinstance(image, UploadedFile):
            if image.size > MAX_FILE_BYTES:
                raise ValidationError(_("The picture is over the %(max)d MB limit.") % {
                    "max": MAX_FILE_BYTES // (1024 * 1024)})
            # MPO is what the JPEG decoder names a JPEG carrying a second picture, as many phones save one.
            if getattr(getattr(image, "image", None), "format", None) not in (*FORMATS, "MPO"):
                raise ValidationError(forms.ImageField.default_error_messages["invalid_image"])
        return image


def _has_alpha(img):
    return img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)


# The min first, or ImageOps.fit upscales a small picture into a blurry one.
def _square(img, max_side):
    side = min(img.width, img.height, max_side)
    return ImageOps.fit(img, (side, side), method=Image.Resampling.LANCZOS)


def _encode(img, alpha):
    buf = BytesIO()
    if alpha:
        img.convert("RGBA").save(buf, format="PNG", optimize=True)
        return ContentFile(buf.getvalue()), "png"
    img.convert("RGB").save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return ContentFile(buf.getvalue()), "jpg"


def derive(fileobj, filename):
    img = _load(fileobj)
    alpha = _has_alpha(img)

    # The random token keeps the name unique, or storage's collision suffix would hide the -lg ending.
    stem = "%s-%s" % (os.path.splitext(os.path.basename(filename))[0][:60], uuid4().hex[:8])

    display_file, ext = _encode(_square(img, DISPLAY_MAX), alpha)

    # Not _square: a small logo still has to fill its cell.
    thumb_file, thumb_ext = _encode(
        ImageOps.fit(img, (THUMB_PX, THUMB_PX), method=Image.Resampling.LANCZOS), alpha)
    return (display_file, f"{stem}{DISPLAY_SUFFIX}.{ext}"), (thumb_file, f"{stem}{THUMB_SUFFIX}.{thumb_ext}")


# Keeps the aspect ratio, unlike derive, and returns the source's dimensions.
def thumbnail(fileobj, filename, max_side, suffix="-th"):
    img = _load(fileobj)
    alpha = _has_alpha(img)
    stem = "%s-%s" % (os.path.splitext(os.path.basename(filename))[0][:60], uuid4().hex[:8])
    small = img.copy()
    small.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    content, ext = _encode(small, alpha)
    return content, f"{stem}{suffix}.{ext}", (img.width, img.height)


def thumb_name(image_name):
    if not image_name:
        return None
    stem, _dot, ext = image_name.rpartition(".")
    if not stem.endswith(DISPLAY_SUFFIX):
        return None
    return f"{stem[:-len(DISPLAY_SUFFIX)]}{THUMB_SUFFIX}.{ext}"


def image_url(fieldfile):
    return media.url(fieldfile.name) if fieldfile else ""


def thumb_url(fieldfile):
    if not fieldfile:
        return ""
    return media.url(thumb_name(fieldfile.name) or fieldfile.name)


# Call from save(), before the super call.
def sync_derivatives(instance, field="image"):
    fieldfile = getattr(instance, field)
    if not fieldfile:
        return
    stored = getattr(instance, "_stored_image", None)
    if fieldfile.name == stored and thumb_name(fieldfile.name):
        return

    # Only an upload is an UploadedFile; a copied row's derivative pair is adopted, not re-derived.
    if thumb_name(fieldfile.name) and not isinstance(getattr(fieldfile, "_file", None), UploadedFile):
        return
    (display, display_name), (thumb, fallback_name) = derive(fieldfile.file, fieldfile.name)

    # save=False: no recursion into Model.save, and the raw upload never lands on disk.
    fieldfile.save(display_name, display, save=False)
    default_storage.save(thumb_name(fieldfile.name) or fallback_name, thumb)


# For a mass edit: one upload stored once, in the instance's folder, for every row to take by name.
def store_upload(instance, upload, field="image"):
    fieldfile = getattr(instance, field)
    (display, display_name), (thumb, fallback_name) = derive(upload, upload.name)
    name = fieldfile.storage.save(fieldfile.field.generate_filename(instance, display_name), display,
                                  max_length=fieldfile.field.max_length)
    default_storage.save(thumb_name(name) or fallback_name, thumb)
    return name
