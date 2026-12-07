# ---------------------------------------------------------------------------
# Signing in: the lockout, two-factor codes, set password links and sign-in by QR.
# Each test drives the real pages through the test client, so axes and the session do what they do in production.
# ---------------------------------------------------------------------------
import ipaddress
from datetime import timedelta
from urllib.parse import urlsplit

import pyotp
from django.contrib.auth import SESSION_KEY
from django.contrib.messages import get_messages
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts import passwords, qr_login
from accounts.models import User
from core.models import SystemSettings

PASSWORD = "Correct-horse-42"


def _sign_in(client, email, password=PASSWORD, ip="10.0.0.1", **extra):
    return client.post(reverse("login"), {"username": email, "password": password}, REMOTE_ADDR=ip, **extra)


def _toasts(resp):
    return [str(m) for m in get_messages(resp.wsgi_request)]


def _two_factor(mode):
    SystemSettings.objects.update_or_create(pk=1, defaults={"two_factor": mode})


class SignInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="alice@example.com", password=PASSWORD)

    def assertSignedIn(self, signed_in=True):
        self.assertEqual(SESSION_KEY in self.client.session, signed_in)

    def test_the_right_password_signs_in(self):
        resp = _sign_in(self.client, "alice@example.com")
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        self.assertSignedIn()

    def test_the_email_is_not_case_sensitive(self):
        _sign_in(self.client, "Alice@Example.COM")
        self.assertSignedIn()

    def test_a_wrong_password_does_not(self):
        resp = _sign_in(self.client, "alice@example.com", "wrong")
        self.assertEqual(_toasts(resp), ["Wrong email or password"])
        self.assertSignedIn(False)

    def test_a_disabled_account_is_told_so_only_after_the_right_password(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertEqual(_toasts(_sign_in(self.client, "alice@example.com", "wrong")), ["Wrong email or password"])
        self.assertEqual(_toasts(_sign_in(self.client, "alice@example.com")), ["Account is disabled"])
        self.assertSignedIn(False)


class LockoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="alice@example.com", password=PASSWORD)
        cls.admin = User.objects.create_superuser(email="admin@example.com", password=PASSWORD)

    def _fail(self, times, ip="10.0.0.1", email="alice@example.com", **extra):
        for _ in range(times):
            _sign_in(self.client, email, "wrong", ip, **extra)

    def _can_sign_in(self, ip="10.0.0.1", **extra):
        self.client.logout()
        _sign_in(self.client, "alice@example.com", PASSWORD, ip, **extra)
        return SESSION_KEY in self.client.session

    def test_four_wrong_passwords_are_allowed(self):
        self._fail(4)
        self.assertTrue(self._can_sign_in())

    def test_five_wrong_passwords_lock_out_even_the_right_one(self):
        self._fail(5)
        resp = _sign_in(self.client, "alice@example.com")
        self.assertEqual(_toasts(resp), ["Locked out for 15 minutes"])
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_the_lock_is_per_address(self):
        self._fail(5, ip="10.0.0.1")
        self.assertTrue(self._can_sign_in(ip="10.0.0.2"))

    def test_fifteen_across_addresses_lock_the_account_everywhere(self):
        for ip in ("10.0.0.1", "10.0.0.2", "10.0.0.3"):
            self._fail(5, ip=ip)
        self.assertFalse(self._can_sign_in(ip="10.0.0.4"))

    def test_every_spelling_of_the_email_shares_the_tries(self):
        for email in ("alice@example.com", "ALICE@example.com", "Alice@Example.com", "alice@EXAMPLE.com",
                      " alice@example.com"):
            self._fail(1, email=email)
        self.assertFalse(self._can_sign_in())

    @override_settings(TRUSTED_PROXY=())
    def test_a_forwarded_address_is_ignored_without_a_trusted_proxy(self):
        for n in range(5):
            self._fail(1, HTTP_X_FORWARDED_FOR=f"192.0.2.{n}")
        self.assertFalse(self._can_sign_in(HTTP_X_FORWARDED_FOR="192.0.2.99"))

    @override_settings(TRUSTED_PROXY=(ipaddress.ip_network("10.0.0.0/24"),))
    def test_a_trusted_proxy_passes_on_the_real_address(self):
        self._fail(5, HTTP_X_FORWARDED_FOR="192.0.2.1")
        self.assertFalse(self._can_sign_in(HTTP_X_FORWARDED_FOR="192.0.2.1"))
        self.assertTrue(self._can_sign_in(HTTP_X_FORWARDED_FOR="192.0.2.2"))

    def test_signing_in_starts_the_count_again(self):
        self._fail(4)
        self.assertTrue(self._can_sign_in())
        self.client.logout()
        self._fail(4)
        self.assertTrue(self._can_sign_in())

    def test_an_admin_can_unlock(self):
        self._fail(5)
        self.client.force_login(self.admin)
        self.client.post(reverse("inventory:user_unlock", args=[self.user.pk]))
        self.assertTrue(self._can_sign_in())


class TwoFactorTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.secret = pyotp.random_base32()
        cls.user = User.objects.create_user(email="alice@example.com", password=PASSWORD)
        cls.user.two_factor_secret = cls.secret
        cls.user.save()
        cls.fresh = User.objects.create_user(email="bob@example.com", password=PASSWORD)

    def setUp(self):
        _two_factor(SystemSettings.TwoFactor.REQUIRED)

    def _code(self, secret=None):
        return pyotp.TOTP(secret or self.secret).now()

    def _enter(self, code, ip="10.0.0.1"):
        return self.client.post(reverse("login_code"), {"code": code}, REMOTE_ADDR=ip)

    def assertSignedIn(self, signed_in=True):
        self.assertEqual(SESSION_KEY in self.client.session, signed_in)

    def test_the_password_alone_does_not_sign_in(self):
        resp = _sign_in(self.client, "alice@example.com")
        self.assertRedirects(resp, reverse("login_code"), fetch_redirect_response=False)
        self.assertSignedIn(False)
        resp = self.client.get(reverse("home"))
        self.assertEqual(urlsplit(resp["Location"]).path, reverse("login"))

    def test_the_code_after_the_password_signs_in(self):
        _sign_in(self.client, "alice@example.com")
        self.assertEqual(_toasts(self._enter("000000" if self._code() != "000000" else "111111")),
                         ["Wrong or used code"])
        self.assertSignedIn(False)
        resp = self._enter(self._code())
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        self.assertSignedIn()

    def test_a_code_works_once(self):
        code = self._code()
        _sign_in(self.client, "alice@example.com")
        self._enter(code)
        self.assertSignedIn()
        self.client.post(reverse("logout"))
        _sign_in(self.client, "alice@example.com")
        self.assertEqual(_toasts(self._enter(code)), ["Wrong or used code"])
        self.assertSignedIn(False)

    def test_a_code_without_the_password_signs_nobody_in(self):
        resp = self._enter(self._code())
        self.assertEqual(_toasts(resp), ["Sign-in expired"])
        self.assertSignedIn(False)

    @override_settings(TWO_FACTOR_WINDOW=timedelta(0))
    def test_the_code_must_follow_the_password_in_time(self):
        _sign_in(self.client, "alice@example.com")
        self.assertEqual(_toasts(self._enter(self._code())), ["Sign-in expired"])
        self.assertSignedIn(False)

    def test_wrong_codes_count_toward_the_lockout(self):
        _sign_in(self.client, "alice@example.com")
        wrong = "000000" if self._code() != "000000" else "111111"
        for _ in range(5):
            self._enter(wrong)
        _sign_in(self.client, "alice@example.com")
        resp = self._enter(self._code())
        self.assertSignedIn(False)
        self.assertEqual(urlsplit(resp["Location"]).path, reverse("login"))

    def test_required_enrols_an_account_without_a_key(self):
        _sign_in(self.client, "bob@example.com")
        key = self.client.get(reverse("login_code")).context["key"]
        self.assertTrue(key)
        self._enter(self._code(key))
        self.assertSignedIn()
        self.fresh.refresh_from_db()
        self.assertEqual(self.fresh.two_factor_secret, key)

    def test_optional_asks_only_an_enrolled_account(self):
        _two_factor(SystemSettings.TwoFactor.OPTIONAL)
        _sign_in(self.client, "bob@example.com")
        self.assertSignedIn()
        self.client.logout()
        _sign_in(self.client, "alice@example.com")
        self.assertSignedIn(False)

    def test_turning_it_off_needs_a_current_code(self):
        _two_factor(SystemSettings.TwoFactor.OPTIONAL)
        self.client.force_login(self.user)
        self.client.post(reverse("two_factor_off"), {"code": ""})
        self.user.refresh_from_db()
        self.assertEqual(self.user.two_factor_secret, self.secret)
        self.client.post(reverse("two_factor_off"), {"code": self._code()})
        self.user.refresh_from_db()
        self.assertEqual(self.user.two_factor_secret, "")


class PasswordLinkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="alice@example.com", first_name="Alice", last_name="A")
        cls.new = "Brand-new-password-77"

    # The link's page moves the token into the session and redirects to the form, which is posted to.
    def _use(self, link):
        page = self.client.get(urlsplit(link).path, follow=True)
        form_url = page.redirect_chain[-1][0] if page.redirect_chain else urlsplit(link).path
        return self.client.post(form_url, {"new_password1": self.new, "new_password2": self.new})

    def test_a_link_sets_the_password_and_signs_in(self):
        resp = self._use(passwords.link(self.user))
        self.assertRedirects(resp, reverse("home"), fetch_redirect_response=False)
        self.assertIn(SESSION_KEY, self.client.session)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new))

    def test_a_link_works_once(self):
        link = passwords.link(self.user)
        self._use(link)
        self.client.logout()
        page = self.client.get(urlsplit(link).path, follow=True)
        self.assertFalse(page.context["validlink"])

    def test_a_forgot_password_link_works_too(self):
        self._use(passwords.link(self.user, passwords.FORGOT))
        self.assertIn(SESSION_KEY, self.client.session)

    def test_with_two_factor_the_link_still_asks_for_the_code(self):
        _two_factor(SystemSettings.TwoFactor.REQUIRED)
        resp = self._use(passwords.link(self.user))
        self.assertRedirects(resp, reverse("login_code"), fetch_redirect_response=False)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_a_disabled_account_gets_its_password_but_no_session(self):
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.user.refresh_from_db()
        self._use(passwords.link(self.user))
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new))


class QrSignInTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(email="alice@example.com", password=PASSWORD)

    def _open(self, link):
        resp = self.client.get(urlsplit(link).path)
        return resp, SESSION_KEY in self.client.session

    def test_a_link_signs_the_phone_in_once(self):
        link = qr_login.link(self.user, reverse("phone_home"))
        resp, signed_in = self._open(link)
        self.assertTrue(signed_in)
        self.assertEqual(resp["Location"], reverse("phone_home"))

        self.client.logout()
        resp, signed_in = self._open(link)
        self.assertFalse(signed_in)
        self.assertEqual(resp["Location"], reverse("phone_login"))

    def test_a_tampered_link_is_refused(self):
        token = urlsplit(qr_login.link(self.user, reverse("phone_home"))).path.rstrip("/").rsplit("/", 1)[1]
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        self.assertFalse(self._open(reverse("phone_qr_login", args=[tampered]))[1])

    def test_a_disabled_account_is_refused(self):
        link = qr_login.link(self.user, reverse("phone_home"))
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertFalse(self._open(link)[1])
