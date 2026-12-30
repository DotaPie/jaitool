# ---------------------------------------------------------------------------
# Gunicorn's settings for the image. GUNICORN_CMD_ARGS in .env overrides any of them.
# ---------------------------------------------------------------------------
import os

from config import settings as app

bind = "0.0.0.0:8000"

# HTTPS_ENABLED makes the same port speak https; config.settings has already refused a missing certificate.
if app.HTTPS_ENABLED:
    certfile = str(app.TLS_CERT)
    keyfile = str(app.TLS_KEY)

# Security: the one place X-Forwarded-Proto is believed (Django has no SECURE_PROXY_SSL_HEADER), and only from these.
forwarded_allow_ips = os.environ.get("TRUSTED_PROXY", "")

# gthread, never sync: sync kills a request at its timeout, a restore halfway through included.
worker_class = "gthread"
workers = 3
threads = 8

if app.env.bool("DEV_GUNICORN_ACCESS_LOG", default=False):
    accesslog = "-"

# Never picks up settings.py: the import above loads it once, in the process every new worker is forked from.
if app.env.bool("DEV_RELOAD_PYTHON", default=False):
    reload = True

# Nothing here uses gunicornc, and its socket fails to start without a writable HOME.
control_socket_disable = True
