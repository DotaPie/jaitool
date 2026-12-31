# ---------------------------------------------------------------------------
# The root URL table and the four error handlers.
# ---------------------------------------------------------------------------
from django.urls import include, path

from accounts import views as accounts_views
from core import setup_views
from core import views as core_views
from inventory import views as inventory_views

urlpatterns = [
    path("", inventory_views.overview, name="home"),
    path("overview/version/", inventory_views.overview_version, name="overview_version"),
    path("overview/update/", inventory_views.overview_update, name="overview_update"),
    path("setup/", setup_views.welcome, name="setup_welcome"),
    path("setup/admin/", setup_views.admin, name="setup_admin"),
    path("setup/general/", setup_views.general, name="setup_general"),
    path("setup/security/", setup_views.security, name="setup_security"),
    path("setup/backups/", setup_views.backups, name="setup_backups"),
    path("setup/cleanup/", setup_views.cleanup, name="setup_cleanup"),
    path("setup/email/", setup_views.email, name="setup_email"),
    path("setup/finish/", setup_views.finish, name="setup_finish"),
    path("system-settings/", core_views.system_settings, name="system_settings"),
    path("system-settings/email-test/", core_views.email_test, name="email_test"),
    path("system-settings/email-summary/", core_views.email_summary, name="email_summary"),
    path("media/<path:name>", core_views.media_file, name="media"),
    path("health/", core_views.health, name="health"),
    path("robots.txt", core_views.robots, name="robots"),

    # backups.find() refuses any name that is not exactly a backup's before it touches the store.
    path("system-settings/backups/", core_views.backup_list, name="backups"),
    path("system-settings/backups/create/", core_views.backup_create, name="backup_create"),
    path("system-settings/backups/upload/", core_views.backup_upload, name="backup_upload"),
    path("system-settings/backups/check-key/", core_views.backup_key_check, name="backup_key_check"),
    path("system-settings/backups/re-encrypt/", core_views.backup_reencrypt, name="backup_reencrypt"),
    path("system-settings/backups/re-encrypt/check/", core_views.backup_reencrypt_check,
         name="backup_reencrypt_check"),
    path("system-settings/backups/<str:name>/download/", core_views.backup_download,
         name="backup_download"),
    path("system-settings/backups/<str:name>/restore/", core_views.backup_restore,
         name="backup_restore"),
    path("system-settings/backups/<str:name>/delete/", core_views.backup_delete,
         name="backup_delete"),
    path("label-design/", inventory_views.label_design, name="label_design"),
    path("label-design/preview/", inventory_views.label_preview, name="label_preview"),

    # The PDF is a plain POST: a file download cannot come back through HTMX.
    path("labels/print/", inventory_views.label_print_form, name="label_print_form"),
    path("labels/print/preview/", inventory_views.label_print_preview, name="label_print_preview"),
    path("labels/pdf/", inventory_views.label_pdf, name="label_pdf"),

    # m/ is the installed phone app's scope and home-screen target: it cannot move without a reinstall.
    path("m/", inventory_views.phone_home, name="phone_home"),

    # The same sign-in inside the scope, so the installed app never shows its out-of-scope browser bar.
    path("m/login/", accounts_views.Login.as_view(next_page="phone_home",
                                                  template_name="phone/login.html"),
         name="phone_login"),
    path("m/login/code/", accounts_views.login_code, {"template": "phone/login_code.html"},
         name="phone_login_code"),
    path("m/qr/<str:token>/", accounts_views.phone_qr_login, name="phone_qr_login"),
    path("m/items/",inventory_views.phone_item_list, name="phone_item_list"),
    path("m/items/find/", inventory_views.phone_item_find, name="phone_item_find"),
    path("m/items/open/", inventory_views.phone_item_open, name="phone_item_open"),
    path("m/items/<int:pk>/", inventory_views.phone_item, name="phone_item"),
    path("m/assemblies/", inventory_views.phone_assembly_list, name="phone_assembly_list"),
    path("m/assemblies/find/", inventory_views.phone_assembly_find, name="phone_assembly_find"),
    path("m/assemblies/open/", inventory_views.phone_assembly_open, name="phone_assembly_open"),
    path("m/assemblies/<int:pk>/", inventory_views.phone_assembly, name="phone_assembly"),
    path("m/assemblies/assign/", inventory_views.phone_assign_list, name="phone_assign_list"),
    path("m/assemblies/assign/find/", inventory_views.phone_assign_list_find,
         name="phone_assign_list_find"),
    path("m/assemblies/assign/open/", inventory_views.phone_assign_list_open,
         name="phone_assign_list_open"),
    path("m/assemblies/<int:pk>/assign/", inventory_views.phone_assign, name="phone_assign"),
    path("m/assemblies/<int:pk>/assign/scan/", inventory_views.phone_assign_scan,
         name="phone_assign_scan"),
    path("m/assemblies/<int:pk>/assign/find/", inventory_views.phone_assign_find,
         name="phone_assign_find"),
    path("m/invoices/", inventory_views.phone_invoice_list, name="phone_invoice_list"),
    path("m/invoices/<int:pk>/", inventory_views.phone_invoice, name="phone_invoice"),
    path("m/invoices/<int:pk>/scan/", inventory_views.phone_invoice_scan, name="phone_invoice_scan"),
    path("m/invoices/<int:pk>/find/", inventory_views.phone_invoice_find, name="phone_invoice_find"),
    path("m/invoices/<int:pk>/price/", inventory_views.phone_invoice_price, name="phone_invoice_price"),
    path("m/invoices/<int:pk>/add/", inventory_views.phone_invoice_add, name="phone_invoice_add"),
    path("m/invoices/<int:pk>/remove/<int:line>/", inventory_views.phone_invoice_remove,
         name="phone_invoice_remove"),
    path("api/v1/", include("inventory.api_urls")),
    path("inventory/", include("inventory.urls")),
    path("", include("accounts.urls")),
]

# Django finds these only in the root URLconf, and only with DEBUG off.
handler400 = "core.views.error_400"
handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
handler500 = "core.views.error_500"
