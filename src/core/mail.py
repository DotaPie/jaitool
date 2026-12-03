# ---------------------------------------------------------------------------
# Outgoing email, over SMTP with what an admin typed into System settings.
# The connection is built from SystemSettings on every send, so a changed setting needs no restart.
# Every failure comes out as MailError, a short lowercase reason that follows "...failed:" in a toast.
# ---------------------------------------------------------------------------
import logging
import smtplib
import socket
import ssl
from email.utils import formataddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

# Bounds every wait: a silent server would otherwise hold a request, or the scheduler's lock, for good.
TIMEOUT = 15  # seconds

FROM_NAME = "JAI Tool"

logger = logging.getLogger(__name__)


class MailError(Exception):
    pass


def enabled():
    from .models import SystemSettings

    return SystemSettings.load().email_enabled


def absolute(path):
    return settings.PUBLIC_URL.rstrip("/") + path


def connection(cfg):
    return get_connection(
        "django.core.mail.backends.smtp.EmailBackend",
        host=cfg.smtp_host, port=cfg.smtp_port,
        username=cfg.smtp_username, password=cfg.smtp_password,
        use_tls=cfg.smtp_security == cfg.SmtpSecurity.STARTTLS,
        use_ssl=cfg.smtp_security == cfg.SmtpSecurity.SSL,
        timeout=TIMEOUT,
    )


def message(cfg, to, subject, template, context):
    site = settings.PUBLIC_URL.split("://", 1)[-1].rstrip("/")
    context = {**context, "name": context.get("name") or to, "site": site}
    text = render_to_string(f"email/{template}.txt", context)
    msg = EmailMultiAlternatives(subject, text, formataddr((FROM_NAME, cfg.email_from)), [to])
    try:
        msg.attach_alternative(render_to_string(f"email/{template}.html", context), "text/html")
    except TemplateDoesNotExist:
        pass
    return msg


def send(to, subject, template, context, cfg=None):
    from .models import SystemSettings

    cfg = cfg or SystemSettings.load()
    if not cfg.email_enabled:
        raise MailError(_("email is off"))
    try:
        connection(cfg).send_messages([message(cfg, to, subject, template, context)])
    except (smtplib.SMTPException, OSError) as exc:
        # The server's own words reach the log only, never the page: see sentence.
        logger.warning("Mail via %s:%s failed: %s", cfg.smtp_host, cfg.smtp_port, exc)
        raise MailError(sentence(exc)) from exc


def send_test(to, name, cfg):
    send(to, _("JAI Tool test email"), "test", {"name": name, "why": _("someone tested the email settings.")},
         cfg=cfg)


# Security: never the server's reply, as any host and port can be tried. Most specific first: some subclass others.
def sentence(exc):
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return _("wrong username or password")
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return _("recipient refused")
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return _("From address refused")
    if isinstance(exc, smtplib.SMTPConnectError):
        return _("not a mail server")
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return _("connection closed")
    if isinstance(exc, smtplib.SMTPResponseException):
        return _("refused with code %(code)d") % {"code": exc.smtp_code}
    if isinstance(exc, ssl.SSLError):
        return _("secure connection failed")
    if isinstance(exc, TimeoutError):
        return ngettext("no answer in %(n)d second", "no answer in %(n)d seconds", TIMEOUT) % {"n": TIMEOUT}
    if isinstance(exc, ConnectionRefusedError):
        return _("connection refused")
    if isinstance(exc, socket.gaierror):
        return _("host not found")
    return _("check host, port and security")
