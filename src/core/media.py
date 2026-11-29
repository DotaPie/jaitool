# ---------------------------------------------------------------------------
# Sending stored files to the browser, and the signed URLs pictures are fetched by.
# A picture URL names the stored file, not a row, so a picture many rows share downloads once.
# Its signature binds it to the user the page was rendered for and to the day.
# ---------------------------------------------------------------------------
import mimetypes
import time
from urllib.parse import quote

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponse, HttpResponseRedirect
from django.urls import reverse
from django.utils.crypto import constant_time_compare, salted_hmac
from django.utils.http import content_disposition_header

from .middleware import get_current_user

DAY = 86400

# Everything under it is a raster Pillow decoded, so showing it inline is safe.
SIGNED_PREFIX = "images/"

# The query parameters a signed bucket link takes to set the response's own headers.
_BUCKET_PARAMS = {"s3": ("ResponseContentDisposition", "ResponseCacheControl"),
                  "azure": ("content_disposition", "cache_control")}


def _signature(user_pk, name, day):
    return salted_hmac("core.media", f"{user_pk}:{day}:{name}", algorithm="sha256").hexdigest()


# Empty outside a request: nobody to sign for.
def url(name):
    user = get_current_user()
    if not name or user is None or not user.is_authenticated:
        return ""
    return "%s?s=%s" % (reverse("media", args=[name]), _signature(user.pk, name, int(time.time()) // DAY))


# Yesterday's too, so a page left open over midnight keeps its pictures.
def signed(user, name, signature):
    if not name.startswith(SIGNED_PREFIX):
        return False
    today = int(time.time()) // DAY
    return any(constant_time_compare(signature, _signature(user.pk, name, day)) for day in (today, today - 1))


# Only after the caller's own permission check: a signed bucket link works for whoever holds it.
def serve_file(name, filename, attachment=False):
    backend = settings.MEDIA_STORAGE_BACKEND
    disposition = content_disposition_header(attachment, filename)
    if backend == "local":
        if settings.MEDIA_SENDFILE_HEADER:
            resp = HttpResponse(content_type=mimetypes.guess_type(filename)[0] or "application/octet-stream")
            resp["Content-Disposition"] = disposition

            # Percent-encoded: a header value must be ASCII, and a stored name keeps its accents.
            resp[settings.MEDIA_SENDFILE_HEADER] = settings.MEDIA_SENDFILE_PREFIX + quote(name)
        else:
            try:
                fh = default_storage.open(name, "rb")
            except FileNotFoundError:
                raise Http404
            resp = FileResponse(fh, as_attachment=attachment, filename=filename)
        resp["Cache-Control"] = f"private, max-age={DAY}"
    else:
        disposition_key, cache_key = _BUCKET_PARAMS[backend]
        resp = HttpResponseRedirect(default_storage.url(name, parameters={
            disposition_key: disposition,
            cache_key: f"private, max-age={settings.STORAGE_URL_EXPIRY}"}))

        # Under the link's own lifetime, or a cached redirect would lead to an expired signature.
        resp["Cache-Control"] = f"private, max-age={settings.STORAGE_URL_EXPIRY // 2}"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
