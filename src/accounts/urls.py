# ---------------------------------------------------------------------------
# The accounts app's routes: sign in, User settings, set password and Forgot password.
# ---------------------------------------------------------------------------
from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.Login.as_view(), name="login"),
    path("login/code/", views.login_code, name="login_code"),
    path("logout/", views.Logout.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
    path("profile/two-factor/on/", views.two_factor_on, name="two_factor_on"),
    path("profile/two-factor/off/", views.two_factor_off, name="two_factor_off"),
    path("profile/api-tokens/create/", views.token_create, name="token_create"),
    path("profile/api-tokens/<int:pk>/edit/", views.token_edit, name="token_edit"),
    path("profile/api-tokens/<int:pk>/delete/", views.token_delete, name="token_delete"),
    path("open-on-phone/", views.open_on_phone, name="open_on_phone"),

    # Mailed out in links, so this path cannot move once one is out.
    path("set-password/<uidb64>/<token>/", views.PasswordSet.as_view(), name="password_set"),
    path("forgot-password/", views.password_forgot, name="password_forgot"),
]
