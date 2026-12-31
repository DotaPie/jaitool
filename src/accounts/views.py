# ---------------------------------------------------------------------------
# Sign in, the set-password page, Forgot password and the self-service User settings page.
# ---------------------------------------------------------------------------
import logging
from concurrent.futures import ThreadPoolExecutor

from django.conf import settings
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import connection as db_connection
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import resolve, reverse, reverse_lazy
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from core import mail, setup
from core.activity import log_activity
from core.http import hx_redirect
from core.models import ActivityLog, SystemSettings
from core.toasts import fail, ok
from inventory import digest, labels

from . import lockout, passwords, qr_login, two_factor
from .forms import ApiTokenForm, EmailAuthenticationForm, PasswordForgotForm, PasswordSetForm, ProfileForm
from .models import ApiToken

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Sign in
# ---------------------------------------------------------------------------

# Always the full cool-off: every attempt during a lock starts it again.
def _locked(request):
    minutes = int(settings.AXES_COOLOFF_TIME.total_seconds() // 60)
    fail(request, ngettext("Locked out for %(n)d minute", "Locked out for %(n)d minutes", minutes)
         % {"n": minutes})


def _signed_in(request, user, remember):
    if remember:
        request.session.set_expiry(settings.SESSION_COOKIE_AGE)
    log_activity(user, ActivityLog.Verb.SIGNED_IN, "signed_in", actor=user)


class Login(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        # Every login_required page sends a stranger here, so this one check puts the wizard first.
        if setup.needed():
            return redirect("setup_welcome")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(email_on=mail.enabled(), **kwargs)

    def form_invalid(self, form):
        if getattr(self.request, "axes_locked_out", False):
            _locked(self.request)
            return super().form_invalid(form)
        for error in form.non_field_errors():
            fail(self.request, error)
        return super().form_invalid(form)

    def form_valid(self, form):
        user, remember = form.get_user(), bool(form.cleaned_data.get("remember"))
        if two_factor.needed(user):
            phone = self.request.resolver_match.url_name == "phone_login"
            two_factor.hold(self.request, user, remember, self.get_success_url())
            return redirect("phone_login_code" if phone else "login_code")
        response = super().form_valid(form)
        _signed_in(self.request, user, remember)
        return response


# Security: the only login() after a password with two-factor on, once the code passes.
@never_cache
def login_code(request, template="registration/login_code.html"):
    back = "phone_login" if template.startswith("phone/") else "login"
    user, held = two_factor.pending(request)

    # Not needed any more when System settings or a reset changed it meanwhile: the sign-in starts over.
    if user is None or not two_factor.needed(user):
        two_factor.drop(request)
        fail(request, _("Sign-in expired"))
        return redirect(back)
    enrolling = not user.two_factor_secret
    secret = user.two_factor_secret or two_factor.candidate(request, user)
    if request.method == "POST":
        if two_factor.locked(request, user):
            two_factor.drop(request)
            _locked(request)
            return redirect(back)
        if enrolling:
            step = two_factor.step_of(secret, request.POST.get("code"))
            passed = step is not None
        else:
            passed = two_factor.verify(user, request.POST.get("code"))
        if passed:
            if enrolling:
                two_factor.enrol(request, user, secret, step)
                log_activity(user, ActivityLog.Verb.EDITED, "two_factor_on", actor=user)
            two_factor.drop(request)
            login(request, user, backend=PasswordSet.post_reset_login_backend)
            _signed_in(request, user, held.get("remember"))
            return redirect(held.get("next") or "home")
        if two_factor.failed(request, user):
            two_factor.drop(request)
            _locked(request)
            return redirect(back)
        fail(request, _("Wrong or used code"))
    return render(request, template, {
        "qr": two_factor.qr(user, secret) if enrolling else "",
        "key": secret if enrolling else ""})


class Logout(auth_views.LogoutView):
    def post(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            log_activity(request.user, ActivityLog.Verb.SIGNED_OUT, "signed_out", actor=request.user)
        return super().post(request, *args, **kwargs)


# ---------------------------------------------------------------------------
# Set password
# ---------------------------------------------------------------------------

class PasswordSet(auth_views.PasswordResetConfirmView):
    template_name = "registration/password_set.html"
    form_class = PasswordSetForm
    success_url = reverse_lazy("home")
    post_reset_login = True
    token_generator = passwords.any_tokens

    # Two backends are configured, so login() must be told which one; axes only refuses, it never authenticates.
    post_reset_login_backend = "django.contrib.auth.backends.ModelBackend"

    def form_valid(self, form):
        # Security: the code step signs in instead, or whoever can read the email would skip two-factor.
        code = form.user.is_active and two_factor.needed(form.user)

        # Security: an admin can make a link for a disabled account, whose session would come back with it.
        self.post_reset_login = form.user.is_active and not code
        response = super().form_valid(form)

        # A lockout from the failed tries that sent them here would refuse the new password too.
        lockout.unlock(form.user.email)
        log_activity(form.user, ActivityLog.Verb.EDITED, "password_set", actor=form.user)
        ok(self.request, _("Password set"))
        if code:
            two_factor.hold(self.request, form.user, False, str(self.success_url))
            return redirect("login_code")
        return response


# ---------------------------------------------------------------------------
# Sign in by QR
# ---------------------------------------------------------------------------

# The phone is sent to the signed page after signing in, so only these may be signed.
_QR_PAGES = ("phone_home", "phone_assign", "phone_invoice")


@login_required
@never_cache
def open_on_phone(request):
    path = request.GET.get("to") or reverse("phone_home")
    try:
        name = resolve(path).url_name
    except Http404:
        name = None
    if name not in _QR_PAGES:
        raise Http404

    # Margin 0: app.css pads the code.
    spec = labels.spec_from({"show": "qr", "margin": 0})
    return HttpResponse(labels.svg(spec, "", qr_login.link(request.user, path)))


def phone_qr_login(request, token):
    found = qr_login.redeem(token)
    if found is None:
        fail(request, _("QR code expired"))
        return redirect("phone_login")
    user, path = found
    login(request, user, backend=PasswordSet.post_reset_login_backend)

    # A date, not a number of seconds: no later visit moves it.
    system = SystemSettings.load()
    if system.qr_sign_in_limited:
        request.session.set_expiry(timezone.now() + system.qr_session_limit)
    else:
        request.session.set_expiry(settings.SESSION_COOKIE_AGE)
    log_activity(user, ActivityLog.Verb.QR_AUTH, "signed_in_qr", actor=user)
    return redirect(path)


# ---------------------------------------------------------------------------
# Forgot password
# ---------------------------------------------------------------------------

# Per process, so each gunicorn worker sends with its own FORGOT_SENDERS threads; a burst waits in line.
_forgot_senders = ThreadPoolExecutor(max_workers=settings.FORGOT_SENDERS, thread_name_prefix="forgot")


# Lookup included, so the page answers equally fast whether an account uses the address or not.
def _send_forgot(asked, email):
    try:
        user = get_user_model().objects.filter(email__iexact=email, is_active=True).first()
        if user is None:
            return
        sent = passwords.take_forgot(user, asked)
        if not sent:
            logger.warning("Forgot password limit reached for %s; no email sent", user.email)
            return
        log_activity(user, ActivityLog.Verb.EDITED, "forgot_asked")
        if sent == settings.FORGOT_ACCOUNT_LIMIT:
            log_activity(user, ActivityLog.Verb.EDITED, "forgot_paused", n=settings.FORGOT_ACCOUNT_LIMIT)
        try:
            passwords.send(user, passwords.FORGOT)
        except mail.MailError as exc:
            logger.warning("set up password link to %s not sent: %s", user.email, exc)
    finally:
        # A thread's database connection is its own, and nothing else would ever close it.
        db_connection.close()


# Security: the same answer for every address and past every limit, so the page cannot reveal who has an account.
def password_forgot(request):
    if not mail.enabled():
        raise Http404
    form = PasswordForgotForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        asked = passwords.note_forgot(lockout.client_ip(request))
        if asked is not None:
            _forgot_senders.submit(_send_forgot, asked, form.cleaned_data["email"])
        ok(request, _("Link sent, if the account exists"))
        return redirect("login")
    return render(request, "registration/password_forgot.html", {"form": form})


# ---------------------------------------------------------------------------
# User settings
# ---------------------------------------------------------------------------

# Whitelisted: the value goes into Alpine state.
PROFILE_TABS = ("general", "security", "tables", "email", "tokens")

TABLE_ROWS = ("sync_page_size", "different_thumbnail_corners", "pop_out_thumbnails", "remember_filters", "row_height")
TABLE_COLUMNS = ("sync_columns", "export_to_csv")
TABLE_FIELDS = TABLE_ROWS + TABLE_COLUMNS + ("thumbnail_corners",)


def _asked_tab(value):
    return value if value in PROFILE_TABS else "general"


@login_required
def profile(request):
    email_on = mail.enabled()
    events = digest.events(request.user) if email_on else []
    if request.method == "POST":
        form = ProfileForm(request.POST, request.FILES, instance=request.user,
                           events=events, email_on=email_on)
        if form.is_valid():
            form.save()
            if form.cleaned_data.get("password"):
                # Without it, changing your own password logs you straight out.
                update_session_auth_hash(request, request.user)
                log_activity(request.user, ActivityLog.Verb.EDITED, "password_changed")
            translation.activate(request.user.preferred_language)
            ok(request, _("User settings saved"))
            return hx_redirect(request, f"{reverse('profile')}?tab={_asked_tab(request.GET.get('tab'))}")
        fail(request, _("Check the form"))
    else:
        form = ProfileForm(instance=request.user, events=events, email_on=email_on)
    if any(name in TABLE_FIELDS for name in form.errors):
        open_tab = "tables"
    elif "password" in form.errors or "password2" in form.errors:
        open_tab = "security"
    elif form.errors:
        open_tab = "general"
    else:
        open_tab = _asked_tab(request.GET.get("tab"))
    api_on = SystemSettings.load().api_enabled
    if (open_tab == "email" and not email_on) or (open_tab == "tokens" and not api_on):
        open_tab = "general"
    groups = {}
    for e in events:
        groups.setdefault(e["group"], []).append(
            {"field": form[form.DIGEST_PREFIX + e["key"]], "tone": e["tone"], "count": e["count"]})
    tfa = two_factor.mode()
    secret = ("" if tfa == SystemSettings.TwoFactor.OFF or request.user.two_factor_secret
              else two_factor.candidate(request, request.user))
    return render(request, "accounts/profile.html", {
        "form": form, "open_tab": open_tab,
        "table_groups": [(_("Rows"), [form[n] for n in TABLE_ROWS]),
                         (_("Columns"), [form[n] for n in TABLE_COLUMNS])],
        "email_on": email_on, "digest_groups": list(groups.items()),
        "two_factor": tfa, "two_factor_qr": two_factor.qr(request.user, secret) if secret else "",
        "two_factor_key": secret,
        "api_enabled": api_on, "api_tokens": request.user.api_tokens.all(),
        "section": _("User settings"), "section_icon": "icons/lucide/profile.html"})


def _profile_back(request, tab="security"):
    return hx_redirect(request, f"{reverse('profile')}?tab={tab}")


@login_required
@require_POST
def two_factor_on(request):
    user = request.user
    if two_factor.mode() == SystemSettings.TwoFactor.OFF or user.two_factor_secret:
        return _profile_back(request)
    secret = two_factor.candidate(request, user)
    step = two_factor.step_of(secret, request.POST.get("code"))
    if step is None:
        fail(request, _("Wrong code"))
        return _profile_back(request)
    two_factor.enrol(request, user, secret, step)
    log_activity(user, ActivityLog.Verb.EDITED, "two_factor_on")
    ok(request, _("Two-factor authentication on"))
    return _profile_back(request)


# Security: only with a current code, which counts toward the lockout, so a hijacked session cannot remove it.
@login_required
@require_POST
def two_factor_off(request):
    user = request.user
    if two_factor.mode() != SystemSettings.TwoFactor.OPTIONAL or not user.two_factor_secret:
        return _profile_back(request)
    if two_factor.locked(request, user):
        _locked(request)
        return _profile_back(request)
    if not two_factor.verify(user, request.POST.get("code")):
        if two_factor.failed(request, user):
            _locked(request)
        else:
            fail(request, _("Wrong or used code"))
        return _profile_back(request)
    two_factor.clear(user)
    log_activity(user, ActivityLog.Verb.EDITED, "two_factor_off")
    ok(request, _("Two-factor authentication off"))
    return _profile_back(request)


# Answers with the popup: the form and its errors, or the new token and the list behind it.
def _token_popup(request, row):
    if not SystemSettings.load().api_enabled:
        return _profile_back(request, "general")
    form, token = ApiTokenForm(request.POST or None, instance=row), ""
    if request.method == "POST" and not form.is_valid():
        fail(request, _("Check the form"))
    elif request.method == "POST" and row.pk is None:
        token = form.save(commit=False).issue()
        log_activity(request.user, ActivityLog.Verb.EDITED, "api_token_created", name=row.name)
    elif request.method == "POST":
        if form.changed_data:
            form.save()
            if "enabled" in form.changed_data:
                log_activity(request.user, ActivityLog.Verb.EDITED,
                             "api_token_enabled" if row.enabled else "api_token_disabled", name=row.name)
            if form.changed_data != ["enabled"]:
                log_activity(request.user, ActivityLog.Verb.EDITED, "api_token_edited", name=row.name)
            ok(request, _("%(name)s saved") % {"name": row.name})
        else:
            ok(request, _("Nothing changed"))
        return _profile_back(request, "tokens")
    return render(request, "accounts/_api_token_modal.html", {
        "form": form, "token": token, "action": request.path,
        "api_tokens": request.user.api_tokens.all()})


@login_required
def token_create(request):
    return _token_popup(request, ApiToken(user=request.user))


@login_required
def token_edit(request, pk):
    return _token_popup(request, get_object_or_404(request.user.api_tokens, pk=pk))


@login_required
@require_POST
def token_delete(request, pk):
    row = get_object_or_404(request.user.api_tokens, pk=pk)
    log_activity(request.user, ActivityLog.Verb.EDITED, "api_token_deleted", name=row.name)
    row.delete()
    ok(request, _("%(name)s deleted") % {"name": row.name})
    return _profile_back(request, "tokens")
