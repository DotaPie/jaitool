# ---------------------------------------------------------------------------
# Outgoing email: set password links, the test email and the summary, read from an in-memory outbox.
# core.mail.connection is swapped for Django's memory backend, so nothing leaves the machine.
# A refusing server is a stand-in that raises the errors smtplib raises; only the short reason reaches a page.
# ---------------------------------------------------------------------------
import re
import smtplib
import socket
import ssl
from datetime import time
from unittest import mock
from urllib.parse import urlsplit

from django import forms
from django.contrib.messages import get_messages
from django.core import mail as outbox
from django.core.mail import get_connection
from django.test import TestCase
from django.urls import reverse

from accounts import passwords
from accounts.models import User
from accounts.perms import Level
from core import alerts, mail
from core.forms import SystemSettingsForm
from core.models import SystemSettings
from inventory import digest
from inventory.models import ItemBlueprint, Location

SERVER_WORDS = b"5.7.8 secret hint from the server"


def _memory(cfg):
    return get_connection("django.core.mail.backends.locmem.EmailBackend")


class _Refusing:
    def __init__(self, exc):
        self.exc = exc

    def send_messages(self, messages):
        raise self.exc

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# The forgot password page hands the send to a thread; here it runs at once, in the test's own transaction.
class _AtOnce:
    def submit(self, fn, *args):
        fn(*args)


def _toasts(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


def _link(message):
    return re.search(r"https?://\S+", message.body).group(0)


# What the System settings page posts: every field as the form shows it, with the changes typed over it.
def _settings_post(**typed):
    data = {}
    for bf in SystemSettingsForm(instance=SystemSettings.load()):
        value = bf.value()
        if isinstance(bf.field.widget, forms.CheckboxInput):
            if value:
                data[bf.html_name] = "on"
        elif isinstance(value, (list, tuple)):
            data[bf.html_name] = [str(v) for v in value]
        else:
            data[bf.html_name] = "" if value is None else str(value)
    return {**data, **typed}


@mock.patch("core.mail.connection", _memory)
class MailTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser(email="admin@example.com", password="Admin-test-12345",
                                                  first_name="Ada")
        SystemSettings.objects.update_or_create(pk=1, defaults={
            "default_item_location": Location.objects.create(name="Main Warehouse"),
            "email_enabled": True, "smtp_host": "smtp.example.com", "smtp_port": 587,
            "email_from": "jaitool@example.com"})

    def setUp(self):
        self.client.force_login(self.admin)

    def _create_user(self):
        return self.client.post(reverse("inventory:user_create"),
                                {"email": "bob@example.com", "first_name": "Bob", "last_name": "B",
                                 "is_superuser": "False"})

    def _forgot(self, email):
        return self.client.post(reverse("password_forgot"), {"email": email}, REMOTE_ADDR="10.0.0.9")

    def test_a_new_user_is_mailed_a_link_to_set_a_password(self):
        self._create_user()
        msg, = outbox.outbox
        self.assertEqual((msg.to, msg.subject, msg.from_email),
                         (["bob@example.com"], "Your JAI Tool account", "JAI Tool <jaitool@example.com>"))
        self.assertIn("Dear Bob,", msg.body)
        self.assertIn(_link(msg), msg.alternatives[0][0])
        self.client.logout()
        page = self.client.get(urlsplit(_link(msg)).path, follow=True)
        self.assertTrue(page.context["validlink"])

    def test_with_email_off_nothing_is_sent_and_forgot_password_is_gone(self):
        SystemSettings.objects.filter(pk=1).update(email_enabled=False)
        resp = self._create_user()
        self.assertEqual(_toasts(resp), ["bob@example.com created"])
        self.assertEqual(outbox.outbox, [])
        with self.assertRaisesMessage(mail.MailError, "email is off"):
            mail.send_test("admin@example.com", "Ada", SystemSettings.load())
        self.client.logout()
        with self.assertLogs("django.request", "WARNING"):
            self.assertEqual(self.client.get(reverse("password_forgot")).status_code, 404)

    def test_a_refused_send_keeps_the_account_and_says_why(self):
        refused = smtplib.SMTPAuthenticationError(535, SERVER_WORDS)
        with mock.patch("core.mail.connection", lambda cfg: _Refusing(refused)), \
                self.assertLogs("core.mail", "WARNING") as log:
            resp = self._create_user()
        self.assertTrue(User.objects.filter(email="bob@example.com").exists())
        self.assertEqual(_toasts(resp), ["bob@example.com created", "Email not sent: wrong username or password"])
        self.assertIn("secret hint", log.output[0])

    def test_forgot_password_mails_only_an_account_that_exists(self):
        self.client.logout()
        with mock.patch("accounts.views._forgot_senders", _AtOnce()), mock.patch("accounts.views.db_connection"):
            for email in ("nobody@example.com", "ADMIN@example.com"):
                self.assertEqual(_toasts(self._forgot(email))[-1], "Link sent, if the account exists")
        msg, = outbox.outbox
        self.assertEqual((msg.to, msg.subject), (["admin@example.com"], "Set a new JAI Tool password"))
        self.assertIn("The link is valid for 15 minutes.", msg.body)
        page = self.client.get(urlsplit(_link(msg)).path, follow=True)
        self.assertTrue(page.context["validlink"])

    def test_forgot_password_stops_after_three_emails_an_hour(self):
        self.client.logout()
        with mock.patch("accounts.views._forgot_senders", _AtOnce()), mock.patch("accounts.views.db_connection"), \
                self.assertLogs("accounts.views", "WARNING"):
            for _ in range(4):
                self._forgot("admin@example.com")
        self.assertEqual(len(outbox.outbox), 3)

    def test_a_link_is_in_the_accounts_language(self):
        eva = User.objects.create_user(email="eva@example.com", first_name="Eva", preferred_language="sk")
        passwords.send(eva, passwords.CREATED)
        self.assertEqual(outbox.outbox[0].subject, "Váš účet v JAI Tool")

    def test_the_test_email_goes_over_the_typed_settings_and_saves_none(self):
        resp = self.client.post(reverse("email_test"),
                                {**_settings_post(email_from="typed@example.com"), "to": str(self.admin.pk)})
        self.assertEqual(_toasts(resp), ["Test email sent to admin@example.com"])
        msg, = outbox.outbox
        self.assertEqual((msg.to, msg.subject, msg.from_email),
                         (["admin@example.com"], "JAI Tool test email", "JAI Tool <typed@example.com>"))
        self.assertEqual(SystemSettings.objects.get(pk=1).email_from, "jaitool@example.com")

    def test_the_test_email_needs_a_provider(self):
        resp = self.client.post(reverse("email_test"), {**_settings_post(smtp_host=""), "to": str(self.admin.pk)})
        self.assertEqual(_toasts(resp), ["Email provider not configured"])
        self.assertEqual(outbox.outbox, [])

    def _subscriber(self, email, **extra):
        return User.objects.create_user(email=email, email_digest=True, perm_item_blueprints=Level.VIEW, **extra)

    def test_the_summary_mails_each_subscriber_their_attention_tab_once_a_day(self):
        ItemBlueprint.objects.create(name="Relay", min_stock=1)
        self._subscriber("eva@example.com", first_name="Eva")
        User.objects.create_user(email="blind@example.com", email_digest=True)
        User.objects.create_user(email="quiet@example.com", perm_item_blueprints=Level.VIEW)
        SystemSettings.objects.filter(pk=1).update(summary_time=time(0, 0), summary_last_run=None)
        with mock.patch.object(digest, "PACE", 0):
            self.assertEqual(digest.run_due(), 1)
            self.assertIsNone(digest.run_due())
        msg, = outbox.outbox
        self.assertEqual(msg.to, ["eva@example.com"])
        self.assertRegex(msg.subject, r"^JAI Tool: Attention \(\d+\)$")
        self.assertIn("Dear Eva,", msg.body)
        self.assertIn("Relay", msg.body)

    def test_a_summary_of_only_muted_events_is_not_sent(self):
        ItemBlueprint.objects.create(name="Relay", min_stock=1)
        eva = self._subscriber("eva@example.com", digest_muted=[key for key, _label, _level in alerts.EVENTS])
        self.assertEqual(digest.send(SystemSettings.load(), [eva]), (0, []))
        self.assertEqual(outbox.outbox, [])

    def test_a_refused_summary_is_reported_per_user(self):
        ItemBlueprint.objects.create(name="Relay", min_stock=1)
        eva = self._subscriber("eva@example.com")
        refused = smtplib.SMTPRecipientsRefused({"eva@example.com": (550, SERVER_WORDS)})
        with mock.patch("core.mail.connection", lambda cfg: _Refusing(refused)), \
                self.assertLogs("inventory.digest", "WARNING"):
            self.assertEqual(digest.send(SystemSettings.load(), [eva]), (0, [("eva@example.com", "recipient refused")]))

    def test_a_failure_reads_as_a_short_reason_never_the_servers_words(self):
        cases = [
            (smtplib.SMTPAuthenticationError(535, SERVER_WORDS), "wrong username or password"),
            (smtplib.SMTPRecipientsRefused({"a@example.com": (550, SERVER_WORDS)}), "recipient refused"),
            (smtplib.SMTPSenderRefused(550, SERVER_WORDS, "a@example.com"), "From address refused"),
            (smtplib.SMTPConnectError(421, SERVER_WORDS), "not a mail server"),
            (smtplib.SMTPServerDisconnected("closed"), "connection closed"),
            (smtplib.SMTPDataError(554, SERVER_WORDS), "refused with code 554"),
            (ssl.SSLError("bad record"), "secure connection failed"),
            (TimeoutError(), "no answer in 15 seconds"),
            (ConnectionRefusedError(), "connection refused"),
            (socket.gaierror("no host"), "host not found"),
            (OSError("other"), "check host, port and security"),
        ]
        for exc, reason in cases:
            with self.subTest(type(exc).__name__), mock.patch("core.mail.connection", lambda cfg, e=exc: _Refusing(e)), \
                    self.assertLogs("core.mail", "WARNING"):
                with self.assertRaises(mail.MailError) as caught:
                    mail.send_test("admin@example.com", "Ada", SystemSettings.load())
                self.assertEqual(str(caught.exception), reason)
