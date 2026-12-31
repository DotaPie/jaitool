# ---------------------------------------------------------------------------
# Django settings for JAI Tool.
# Everything a deploy decides comes from the environment: .env under compose, a Secret on AKS.
# ---------------------------------------------------------------------------
import ipaddress
import os
import re
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

import environ
import pyrage
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent  # src/
REPO_DIR = BASE_DIR.parent

env = environ.Env()
environ.Env.read_env(REPO_DIR / ".env")

# Security: an install still holding a placeholder from the example must not start, and must say which ones.
_PLACEHOLDERS = sorted(name for name, value in os.environ.items() if "change-me" in value)
if _PLACEHOLDERS:
    raise ImproperlyConfigured("Still change-me, replace it in .env: " + ", ".join(_PLACEHOLDERS))

# ---------------------------------------------------------------------------
# Bootstrap
# ---------------------------------------------------------------------------

# Holds media/ and backups/ side by side: never backups inside media/, which is served.
STORAGE_ROOT = Path(env("STORAGE_ROOT", default=str(REPO_DIR / "storage")))

# ---------------------------------------------------------------------------
# Core
# ---------------------------------------------------------------------------

# Security: refuses to start on the .env.example placeholder or a short, guessable value.
def _secret(name, min_length, required):
    value = env(name, default="").strip()
    if value == "change-me" or ((value or required) and len(value) < min_length):
        raise ImproperlyConfigured(
            f"{name} is the .env.example placeholder, or shorter than {min_length} characters. "
            f"Put a random value in .env, for example from: openssl rand -hex {min_length}")
    return value


# No default: a fallback key would be one every install shares.
SECRET_KEY = _secret("SECRET_KEY", 48, required=True)

# Optional: only the first-run wizard asks for it, and it may be removed once setup is done.
SETUP_TOKEN = _secret("SETUP_TOKEN", 16, required=False)


# Security: every backup is encrypted for it, so a placeholder or a typo must stop the app, not store plain backups.
def _backup_key():
    value = env("BACKUP_KEY", default="").strip()
    try:
        pyrage.x25519.Identity.from_str(value)
    except pyrage.IdentityError:
        raise ImproperlyConfigured(
            "BACKUP_KEY is missing, the .env.example placeholder, or not an age key. Make one with: "
            "docker compose run --rm --no-deps --entrypoint python web "
            "-c \"import pyrage; print(pyrage.x25519.Identity.generate())\"") from None
    return value


# Its own key, never SECRET_KEY: that one may be replaced at any time, and old backups must still open.
BACKUP_KEY = _backup_key()

# A DEV_ switch is never true in prod.
DEBUG = env.bool("DEV_DJANGO_DEBUG", default=False)

# Baked in by the build workflow; a <branch>-<sha> version never parses, so a branch build never offers an update.
APP_VERSION = env("APP_VERSION", default="dev")
GITHUB_REPO = env("GITHUB_REPO", default="DotaPie/jaitool")

# Every host on purpose (an IP, a hostname or a proxy alike): emailed and printed links use PUBLIC_URL, never the Host header.
ALLOWED_HOSTS = ["*"]

# ---------------------------------------------------------------------------
# Address
# ---------------------------------------------------------------------------

HTTPS_ENABLED = env.bool("HTTPS_ENABLED", default=False)

# Read by gunicorn.conf.py too: under ./certs on the host, mounted read-only.
TLS_CERT = REPO_DIR / "certs" / "fullchain.pem"
TLS_KEY = REPO_DIR / "certs" / "privkey.pem"


# Security: https without its certificate must stop the app with a reason.
def _check_certs():
    if HTTPS_ENABLED:
        for path in (TLS_CERT, TLS_KEY):
            if not (path.is_file() and os.access(path, os.R_OK)):
                raise ImproperlyConfigured(f"HTTPS_ENABLED needs a readable {path.name} in certs. Missing: {path}")


_check_certs()


# Security: gunicorn.conf.py reads the same variable raw, so a value that is not addresses must stop both.
def _networks(name):
    raw = env(name, default="").strip()
    try:
        return tuple(ipaddress.ip_network(p.strip(), strict=False) for p in raw.split(",") if p.strip())
    except ValueError:
        raise ImproperlyConfigured(
            f"{name} must be the proxy's address or range, comma separated (for example 172.16.0.0/12), "
            f"or empty with no proxy. It is: {raw}") from None


# Forwarded headers are believed only from these addresses. Empty: no proxy, so from nobody.
TRUSTED_PROXY = _networks("TRUSTED_PROXY")


# No default: a guessed address ends up printed on QR labels that no phone can open.
def _public_url():
    url = env("PUBLIC_URL", default="").strip().rstrip("/")
    try:
        parts = urlsplit(url)

        # Reading the port raises on one that is not a number from 0 to 65535.
        parts.port
    except ValueError:
        parts = None
    if not parts or parts.scheme not in ("http", "https") or not parts.hostname or " " in url:
        raise ImproperlyConfigured(
            "PUBLIC_URL must be the full address people open, with the port unless it is 80 or 443, for "
            f"example https://jaitool.example.com or http://192.168.1.20:8000. It is: {url}")
    return url


# Emailed links and QR labels carry it, so a phone must reach it.
PUBLIC_URL = _public_url()

# ---------------------------------------------------------------------------
# Apps
# ---------------------------------------------------------------------------

# auth.W004: the email is unique ignoring case, through a constraint on UPPER(email) rather than unique=True.
SILENCED_SYSTEM_CHECKS = ["auth.W004", "axes.W002"]  # axes.W002: no AxesMiddleware, Login toasts it

INSTALLED_APPS = [
    # No django.contrib.admin: its delete button hard-deletes straight past the soft delete.
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",  # pg_trgm extension + GIN trigram indexes on name/search_text
    "simple_history",
    "django_htmx",
    "axes",
    "core",
    "accounts",
    "inventory",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",

    # Above WhiteNoise and DatabaseDownMiddleware, so static files and the 503 page carry it too.
    "core.middleware.NoIndexMiddleware",
    "core.middleware.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",

    # Above DatabaseDownMiddleware, which answers early on a dead database and would hide it.
    "core.middleware.ProxySchemeMiddleware",

    # Above the session and auth middleware, both of which are database-backed, so it wraps them.
    "core.middleware.DatabaseDownMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.ApiTokenMiddleware",
    "accounts.middleware.SessionRefreshMiddleware",
    "accounts.middleware.SignInRedirectMiddleware",
    "accounts.middleware.UserLanguageMiddleware",
    "accounts.perms.AreaGateMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "core.middleware.CurrentUserMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "core.middleware.CsvExportMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# Gunicorn never empties the template cache, so dev turns it off and an edited template shows on F5.
_TEMPLATE_LOADERS = ["django.template.loaders.filesystem.Loader",
                     "django.template.loaders.app_directories.Loader"]
if not env.bool("DEV_RELOAD_TEMPLATES", default=False):
    _TEMPLATE_LOADERS = [("django.template.loaders.cached.Loader", _TEMPLATE_LOADERS)]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "OPTIONS": {
            "loaders": _TEMPLATE_LOADERS,
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "django.template.context_processors.i18n",
                "core.context_processors.app",
                "accounts.perms.page_access",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

DATABASES = {"default": env.db_url("DATABASE_URL")}
DATABASES["default"].setdefault("CONN_MAX_AGE", 60)

# A restore cuts every other connection; without this, each one's next request is a 500.
DATABASES["default"].setdefault("CONN_HEALTH_CHECKS", True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------

AUTH_USER_MODEL = "accounts.User"

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# Counted in Postgres (axes' database handler, extended), never Django's cache: that is per process here.
AXES_HANDLER = "accounts.lockout.LockoutHandler"

# Per address, then per account across every address: LockoutHandler reads them in this order.
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"], "username"]
AXES_RESET_ON_SUCCESS = True
AXES_DISABLE_ACCESS_LOG = True

# Masked by default, a failed sign-in's log line names neither the account nor the address. Passwords stay masked.
AXES_SENSITIVE_PARAMETERS = []

# The default reads email, which the failure signal does not carry: no failure would be counted.
AXES_USERNAME_FORM_FIELD = "username"
AXES_USERNAME_CALLABLE = "accounts.lockout.username"
AXES_CLIENT_IP_CALLABLE = "accounts.lockout.client_ip"

# Argon2 first: the first one hashes, the rest only verify legacy hashes.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.BCryptSHA256PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# Sign-in limits
# ---------------------------------------------------------------------------

AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=15)

# Not an axes setting: LockoutHandler's ceiling across every address, so many addresses cannot each take 5.
ACCOUNT_FAILURE_LIMIT = 15

# Forgot password's links. A new account's link, and an admin's from the Actions tab, last WELCOME_LINK_TIMEOUT.
PASSWORD_RESET_TIMEOUT = 60 * 15
WELCOME_LINK_TIMEOUT = 60 * 60 * 24 * 7

# Remember me sets SESSION_COOKIE_AGE, which restarts on use; unticked, the session ends with the browser.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 30
SESSION_EXPIRE_AT_BROWSER_CLOSE = True

# From the right password to the code; long enough to install an authenticator app and enrol.
TWO_FACTOR_WINDOW = timedelta(minutes=10)

FORGOT_ACCOUNT_LIMIT = 3
FORGOT_ADDRESS_LIMIT = 10
FORGOT_WINDOW = timedelta(hours=1)

# Per gunicorn worker: the app as a whole sends with workers times this many threads.
FORGOT_SENDERS = 2

# ---------------------------------------------------------------------------
# Languages
# ---------------------------------------------------------------------------

LANGUAGE_CODE = env("LANGUAGE_CODE", default="en")

# Never list a language whose catalog is unfilled: Django's bundled translations leak through.
LANGUAGES = [
    ("en", "English"),
    ("sk", "Slovenčina"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = env("TIME_ZONE", default="UTC")
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static and media
# ---------------------------------------------------------------------------

STATIC_URL = "static/"
STATIC_ROOT = REPO_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]

# One switch for both: finders without autorefresh serve an edited file at its old length.
_RELOAD_STATIC = env.bool("DEV_RELOAD_STATIC", default=False)

# Spelled out, never left to WhiteNoise's defaults, which follow DEBUG.
WHITENOISE_USE_FINDERS = _RELOAD_STATIC
WHITENOISE_AUTOREFRESH = _RELOAD_STATIC
WHITENOISE_MAX_AGE = 0 if _RELOAD_STATIC else 60  # seconds a browser reuses a file; 0 lets a plain F5 show an edit

MEDIA_URL = "media/"
MEDIA_ROOT = STORAGE_ROOT / "media"

# Order matters: the limit sees each chunk before the two stock handlers keep it.
FILE_UPLOAD_HANDLERS = [
    "core.attachments.UploadLimitHandler",
    "django.core.files.uploadhandler.MemoryFileUploadHandler",
    "django.core.files.uploadhandler.TemporaryFileUploadHandler",
]

# ---------------------------------------------------------------------------
# File storage
# ---------------------------------------------------------------------------

# Each render signs afresh, so this only has to outlast a tab left open.
STORAGE_URL_EXPIRY = 3600

# Media and backups each pick their own backend, read from the MEDIA_ or BACKUP_ variables.
MEDIA_STORAGE_BACKEND = env("MEDIA_STORAGE_BACKEND", default="local")

# Local media only: the server in front then sends the named file itself, so it must read the media folder.
MEDIA_SENDFILE_HEADER = env("MEDIA_SENDFILE_HEADER", default="")
MEDIA_SENDFILE_PREFIX = env("MEDIA_SENDFILE_PREFIX", default="")


# The bucket or container must be PRIVATE: a backup is the whole database.
def _store(prefix, var):
    backend = env(f"{var}_STORAGE_BACKEND", default="local")
    if backend == "local":
        return {"BACKEND": "django.core.files.storage.FileSystemStorage",
                "OPTIONS": {"location": STORAGE_ROOT / prefix}}
    if backend == "s3":
        endpoint = env(f"{var}_S3_ENDPOINT_URL", default="")
        return {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": {
            "bucket_name": env(f"{var}_S3_BUCKET", default="jaitool"),
            "location": prefix,
            "endpoint_url": endpoint or None,
            "region_name": env(f"{var}_S3_REGION", default="") or None,
            "access_key": env(f"{var}_S3_ACCESS_KEY", default="") or None,
            "secret_key": env(f"{var}_S3_SECRET_KEY", default="") or None,

            # Path style on any endpoint but AWS's own: a self-hosted MinIO has no bucket subdomain.
            "addressing_style": "path" if endpoint else None,

            # Left to boto3, a link signed for us-east-1 uses SigV2, which AWS refuses on new buckets.
            "signature_version": "s3v4",

            # Off for media, or a second manual.pdf on a row silently replaces the first. On for backups, re-encrypted in place.
            "file_overwrite": prefix == "backups",
            "querystring_expire": STORAGE_URL_EXPIRY,
        }}
    if backend == "azure":
        return {"BACKEND": "core.azure.AzureStorage", "OPTIONS": {
            "connection_string": env(f"{var}_AZURE_CONNECTION_STRING"),
            "azure_container": env(f"{var}_AZURE_CONTAINER", default="jaitool"),
            "location": prefix,

            # As file_overwrite for S3 above.
            "overwrite_files": prefix == "backups",

            # Unset, Azure hands out plain blob URLs, which a private container answers with a 403.
            "expiration_secs": STORAGE_URL_EXPIRY,
        }}
    raise ImproperlyConfigured("%s_STORAGE_BACKEND must be local, s3 or azure, not %r." % (var, backend))


STORAGES = {
    "default": _store("media", "MEDIA"),

    # Never served, unlike media: a dump there would be one guessed URL away from anyone.
    "backups": _store("backups", "BACKUP"),

    # Never the manifest storage: that raises in {% static %} until collectstatic has run.
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# A backup or restore started from the page runs in its request: a proxy in front must wait as long.
BACKUP_TIMEOUT = env.int("BACKUP_TIMEOUT", default=900)

# ---------------------------------------------------------------------------
# Map
# ---------------------------------------------------------------------------

MAP_TILES = env.bool("MAP_TILES", default=True)
MAP_TILE_URL = env("MAP_TILE_URL", default="https://tile.openstreetmap.org/{z}/{x}/{y}.png")
MAP_TILE_ATTRIBUTION = env(
    "MAP_TILE_ATTRIBUTION",
    default='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
)

# Without it OSM answers 403 on every tile: Django's same-origin default sends it no Referer.
MAP_TILE_REFERRER_POLICY = env("MAP_TILE_REFERRER_POLICY",
                               default="strict-origin-when-cross-origin")
MAP_GEOCODING = env.bool("MAP_GEOCODING", default=True)
MAP_GEOCODER_URL = env("MAP_GEOCODER_URL", default="https://nominatim.openstreetmap.org")

# Nominatim's policy blocks generic User-Agents; never send a browser string here.
MAP_GEOCODER_AGENT = env("MAP_GEOCODER_AGENT",
                         default=f"JAITool/{APP_VERSION} (internal inventory tool)")
MAP_GEOCODER_TIMEOUT = env.float("MAP_GEOCODER_TIMEOUT", default=4.0)

# The geocode table is made by inventory migration 0093, so renaming it needs a new migration.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "geocode": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "geocode_cache",
        "OPTIONS": {"MAX_ENTRIES": 10000},
    },
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

LOG_LEVEL = env("LOG_LEVEL", default="INFO").strip().upper()

# Without it, DEBUG off mails every 500 traceback to the empty ADMINS, so it is lost.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": LOG_LEVEL},

    # Named, or it keeps Django's own handlers: a console for DEBUG only, and mail_admins.
    "loggers": {"django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False}},
}

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------

SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"

# No SSL redirect or HSTS: either would break every plain-http install.
SILENCED_SYSTEM_CHECKS += ["security.W004", "security.W008"]

if PUBLIC_URL.startswith("https://"):
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[PUBLIC_URL])


# A {s} subdomain placeholder in a tile URL becomes the policy's own wildcard.
def _origin(url):
    parts = urlsplit(url)
    return "%s://%s" % (parts.scheme, re.sub(r"\{[^}]*\}", "*", parts.netloc))


# A picture in a bucket is a redirect to it, and AWS and Azure name the host per region and account.
_IMG_SRC = ["'self'", "data:", "blob:"]
if MAP_TILES:
    _IMG_SRC.append(_origin(MAP_TILE_URL))
if MEDIA_STORAGE_BACKEND != "local":
    _media_endpoint = env("MEDIA_S3_ENDPOINT_URL", default="")
    _IMG_SRC.append(_origin(_media_endpoint) if _media_endpoint else "https:")

# Script files from this site only: an injected tag, on* attribute or eval never runs. Alpine is its CSP build.
CONTENT_SECURITY_POLICY = "; ".join([
    "default-src 'self'",
    "script-src 'self'",

    # Inline styles stay allowed: the markup, htmx and Leaflet all write style attributes.
    "style-src 'self' 'unsafe-inline'",
    "img-src " + " ".join(_IMG_SRC),
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"
