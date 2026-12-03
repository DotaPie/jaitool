# ---------------------------------------------------------------------------
# Secrets the server must read back in clear (the SMTP password, two-factor keys), encrypted at rest.
# The key is derived from SECRET_KEY: after it changes, every stored secret reads as empty.
# ---------------------------------------------------------------------------
import base64
import logging

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models
from django.utils.crypto import salted_hmac

logger = logging.getLogger(__name__)

_warned = False


def _fernet():
    key = salted_hmac("core.crypto", "fernet", secret=settings.SECRET_KEY, algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


def seal(text):
    return _fernet().encrypt(text.encode()).decode() if text else ""


def unseal(token):
    global _warned
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        # Once per process: SystemSettings is read on most requests.
        if not _warned:
            _warned = True
            logger.warning("A stored secret does not decrypt, so it reads as empty: SECRET_KEY has changed.")
        return ""


# Equality lookups work only against "": every encryption of one value differs.
class SealedField(models.TextField):
    def from_db_value(self, value, expression, connection):
        return unseal(value)

    def get_prep_value(self, value):
        return seal(super().get_prep_value(value) or "")
