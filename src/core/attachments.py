# ---------------------------------------------------------------------------
# Attachment rules: where a file is stored, what may be uploaded, and which icon its row shows.
# The upload view, the model and the drop zone's client-side pre-check all read the limits from here.
# UploadLimitHandler enforces them while a request body is still arriving.
# ---------------------------------------------------------------------------
import os

from django.contrib.auth import get_user
from django.core.exceptions import RequestDataTooBig, TooManyFilesSent
from django.core.files.uploadhandler import FileUploadHandler
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from .http import is_api

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_FILES = 20

# A deny-list: what keeps an upload safe to serve is the download view's attachment and nosniff headers.
BLOCKED_EXTS = {".exe", ".bat", ".msi"}

ICON_BY_EXT = {
    ".pdf": "pdf",
    ".jpg": "image", ".jpeg": "image", ".png": "image", ".gif": "image",
    ".webp": "image", ".bmp": "image", ".svg": "image", ".heic": "image",
    ".zip": "archive", ".rar": "archive", ".7z": "archive", ".tar": "archive", ".gz": "archive",
    ".xls": "sheet", ".xlsx": "sheet", ".csv": "sheet",
    ".doc": "doc", ".docx": "doc", ".odt": "doc", ".rtf": "doc", ".txt": "doc",
}
DEFAULT_ICON = "files"


def extension(name):
    return os.path.splitext(name or "")[1].lower()


# The extension, never content_type, which is untrusted and usually octet-stream.
def icon_for(name):
    return ICON_BY_EXT.get(extension(name), DEFAULT_ICON)


# Module-level: a migration serialises upload_to by reference. Changing it means moving every blob.
def attachment_path(instance, filename):
    return f"files/{instance.entity_type}/{instance.entity_id}/{filename}"


def msg_blocked(name):
    return _("%(name)s is not allowed") % {"name": name}


def msg_too_big(name):
    return _("%(name)s is over %(max)d MB") % {"name": name, "max": MAX_FILE_BYTES // (1024 * 1024)}


def msg_too_many():
    return ngettext("Max %(n)d file at once", "Max %(n)d files at once", MAX_FILES) % {"n": MAX_FILES}


def rejection(name, size):
    if extension(name) in BLOCKED_EXTS:
        return msg_blocked(name)
    if size > MAX_FILE_BYTES:
        return msg_too_big(name)
    return None


# A literal {name} hole for fileDrop() to fill: a static .js file has no gettext.
def client_rules():
    return {
        "max_files": MAX_FILES,
        "max_bytes": MAX_FILE_BYTES,
        "blocked": sorted(BLOCKED_EXTS),
        "blocked_msg": msg_blocked("{name}"),
        "too_big_msg": msg_too_big("{name}"),
        "too_many_msg": msg_too_many(),
        "icons": dict(ICON_BY_EXT),
        "default_icon": DEFAULT_ICON,
    }


# ---------------------------------------------------------------------------
# Upload handler
# ---------------------------------------------------------------------------

# Security: the views check sizes only once the whole body is on disk; this stops a file while it arrives.
class UploadLimitHandler(FileUploadHandler):
    def __init__(self, request=None):
        super().__init__(request)

        # The API's user is its token's; get_user would read the browser's session.
        user = request.user if is_api(request) else get_user(request)
        self.files = 0

        # Signed out, none: the CSRF check reads the body before any view can refuse a stranger.
        self.max_files = MAX_FILES if user.is_authenticated else 0
        self.max_bytes = MAX_FILE_BYTES

        # A backup is the whole database and every upload, so only an admin's upload of one is unlimited.
        if user.is_active and user.is_superuser and request.path_info == reverse("backup_upload"):
            self.max_bytes = None

    def new_file(self, *args, **kwargs):
        self.files += 1
        if self.files > self.max_files:
            raise TooManyFilesSent("More than %d files in one upload." % self.max_files)

    def receive_data_chunk(self, raw_data, start):
        if self.max_bytes is not None and start + len(raw_data) > self.max_bytes:
            raise RequestDataTooBig("A file over %d bytes." % self.max_bytes)
        return raw_data

    def file_complete(self, file_size):
        return None
