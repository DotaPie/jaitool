# ---------------------------------------------------------------------------
# The first-run wizard: eight pages that end with an admin account and the System settings.
# Open only while setup.needed(), so until the first account exists; every page 404s after.
# The answers accumulate in the session and setup.apply writes them all at once, on Finish.
# No login_required or perms.require below: there are no accounts yet, the setup token stands in.
# ---------------------------------------------------------------------------
import functools
from datetime import time
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from accounts.forms import SetupAdminForm

from . import mail, setup
from .forms import SetupBackupsForm, SetupCleanupForm, SetupEmailForm, SetupGeneralForm, SetupSecurityForm
from .models import SystemSettings
from .setup import DEFAULT_LOCATION_NAME
from .toasts import fail, ok
from .views import schedule_context

SESSION_KEY = "setup"

# An index here is the index everywhere below: the step a view carries, the page it renders, its Next.
STEPS = [
    ("setup_welcome", gettext_lazy("Setup token verification")),
    ("setup_admin", gettext_lazy("First admin account")),
    ("setup_general", gettext_lazy("General")),
    ("setup_security", gettext_lazy("Security")),
    ("setup_backups", gettext_lazy("Backups")),
    ("setup_cleanup", gettext_lazy("Automatic cleanup")),
    ("setup_email", gettext_lazy("Email")),
    ("setup_finish", gettext_lazy("JAI Tool is ready :)")),
]

# Each page's answers are kept in the session under its route name.
SETTINGS_FORMS = {
    "setup_general": SetupGeneralForm,
    "setup_security": SetupSecurityForm,
    "setup_backups": SetupBackupsForm,
    "setup_cleanup": SetupCleanupForm,
    "setup_email": SetupEmailForm,
}


# ---------------------------------------------------------------------------
# Answers
# ---------------------------------------------------------------------------

def _state(request):
    return request.session.get(SESSION_KEY) or {}


def _save(request, state):
    # Reassigned, never mutated in place: the session cannot see a change inside a nested dict.
    request.session[SESSION_KEY] = state


def _gap(state, index):
    if index >= 1 and not state.get("token_ok"):
        return "setup_welcome"
    if index >= 2 and not state.get("admin"):
        return "setup_admin"
    return ""


def step(index):
    def wrap(view):
        @functools.wraps(view)
        def inner(request, *args, **kwargs):
            if not setup.needed():
                raise Http404
            landing = _gap(_state(request), index)
            if landing:
                return redirect(landing)
            request.setup = _state(request)
            return view(request, *args, **kwargs)
        return inner
    return wrap


def _page(request, template, index, **extra):
    context = {
        "step_no": index + 1,
        "step_count": len(STEPS),
        "title": STEPS[index][1],
        "back": STEPS[index - 1][0] if index else "",
    }
    context.update(extra)
    return render(request, template, context)


# ---------------------------------------------------------------------------
# 1. Welcome
# ---------------------------------------------------------------------------

# Renders its own toast container: one in setup/base.html would 500 the database-down page.
@step(0)
def welcome(request):
    have_token = bool(setup.token())
    if request.method == "POST" and have_token:
        if setup.token_ok(request.POST.get("token")):
            state = request.setup
            state["token_ok"] = True
            _save(request, state)
            return redirect("setup_admin")
        fail(request, _("Wrong setup token"))
    return _page(request, "setup/welcome.html", 0, have_token=have_token,
                 next_disabled=not have_token)


# ---------------------------------------------------------------------------
# 2. First admin account
# ---------------------------------------------------------------------------

@step(1)
def admin(request):
    state = request.setup
    if request.method == "POST":
        form = SetupAdminForm(request.POST)
        if form.is_valid():
            state["admin"] = {
                "email": form.cleaned_data["email"],
                "first_name": form.cleaned_data["first_name"],
                "last_name": form.cleaned_data["last_name"],

                # Hashed here, so the plaintext is never written anywhere, the session row included.
                "password_hash": make_password(form.cleaned_data["password"]),
            }
            _save(request, state)
            return redirect("setup_general")
    else:
        stored = state.get("admin") or {}
        form = SetupAdminForm(
            initial={k: stored.get(k) for k in ("email", "first_name", "last_name")})
    return _page(request, "setup/admin.html", 1, form=form)


# ---------------------------------------------------------------------------
# 3.-7. System settings
# ---------------------------------------------------------------------------

def _defaults(form_class):
    blank = SystemSettings()
    data = {name: getattr(blank, name) for name in form_class.ASKED if hasattr(blank, name)}
    if "location_name" in form_class.ASKED:
        data["location_name"] = DEFAULT_LOCATION_NAME
    return data


# The session stores JSON, so a time goes in as HH:MM and a decimal as text; both parse back on Finish.
def _answers(form):
    return {name: value.strftime("%H:%M") if isinstance(value, time)
            else str(value) if isinstance(value, Decimal) else value
            for name, value in form.cleaned_data.items()}


def _form(request, index):
    form_class = SETTINGS_FORMS[STEPS[index][0]]
    return form_class(request.POST or None,
                      initial=request.setup.get(STEPS[index][0]) or _defaults(form_class))


def _next(request, index, form):
    state = request.setup
    state[STEPS[index][0]] = _answers(form)
    _save(request, state)
    return redirect(STEPS[index + 1][0])


def _render(request, index, form, **extra):
    template = "setup/%s.html" % STEPS[index][0].removeprefix("setup_")
    return _page(request, template, index, form=form, **schedule_context(form), **extra)


def _settings_step(request, index):
    form = _form(request, index)
    if request.method == "POST" and form.is_valid():
        return _next(request, index, form)
    return _render(request, index, form)


@step(2)
def general(request):
    return _settings_step(request, 2)


@step(3)
def security(request):
    return _settings_step(request, 3)


@step(4)
def backups(request):
    return _settings_step(request, 4)


@step(5)
def cleanup(request):
    return _settings_step(request, 5)


# The SMTP password rides in the session until Finish: it is sent as typed, so there is no hash.
@step(6)
def email(request):
    form = _form(request, 6)
    if request.method == "POST" and form.is_valid():
        if not request.POST.get("test"):
            return _next(request, 6, form)
        admin = request.setup["admin"]
        try:
            mail.send_test(admin["email"], admin.get("first_name"), form.instance)
        except mail.MailError as exc:
            fail(request, _("Test email failed: %(why)s") % {"why": exc})
        else:
            ok(request, _("Test email sent to %(to)s") % {"to": admin["email"]})
    return _render(request, 6, form, test_label=_("Send test email"))


# ---------------------------------------------------------------------------
# 8. Finish
# ---------------------------------------------------------------------------

@step(7)
def finish(request):
    state = request.setup
    error = ""
    if request.method == "POST":
        titles = dict(STEPS)
        pages = [(titles[name], form_class, state.get(name) or _defaults(form_class))
                 for name, form_class in SETTINGS_FORMS.items()]
        try:
            setup.apply(state["admin"], pages)
        except setup.SetupError as exc:
            error = str(exc)
        else:
            request.session.flush()
            ok(request, _("JAI Tool is set up"))
            return redirect("login")
    return _page(request, "setup/finish.html", 7, error=error)
