# ---------------------------------------------------------------------------
# The image's HEALTHCHECK: asks the running app for /health/ in the scheme it serves.
# An answer other than 200, or none in time, raises and exits 1, which Docker counts as unhealthy.
# ---------------------------------------------------------------------------
import ssl
import urllib.request

from config import settings

context = None
if settings.HTTPS_ENABLED:
    # The certificate names the public address, never 127.0.0.1, so it cannot be verified from in here.
    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE

scheme = "https" if settings.HTTPS_ENABLED else "http"
urllib.request.urlopen(f"{scheme}://127.0.0.1:8000/health/", timeout=4, context=context)
