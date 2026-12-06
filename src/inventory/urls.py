# ---------------------------------------------------------------------------
# The inventory app's routes, grouped by entity.
# Every entity's History, Gallery and Files routes are generated from views.ENTITY_PAGES at the bottom.
# ---------------------------------------------------------------------------
from django.urls import path

from . import views

app_name = "inventory"

urlpatterns = [
    # Activity
    path("history/", views.history_feed, name="activity_feed"),
    path("history/<str:etype>/<int:pk>/", views.history_feed, name="entity_history"),

    # Categories
    path("categories/", views.category_list, name="category_list"),
    path("categories/new/", views.category_create, name="category_create"),
    path("categories/import/", views.import_csv, {"kind": "category"}, name="category_import"),
    path("categories/default-thumbnail/", views.default_thumbnail, {"kind": "category"},
         name="category_thumbnail"),
    path("categories/<int:pk>/", views.category_preview, name="category_preview"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),

    # Partners
    path("partners/", views.partner_list, name="partner_list"),
    path("partners/new/", views.partner_create, name="partner_create"),
    path("partners/import/", views.import_csv, {"kind": "partner"}, name="partner_import"),
    path("partners/default-thumbnail/", views.default_thumbnail, {"kind": "partner"},
         name="partner_thumbnail"),
    path("partners/<int:pk>/", views.partner_preview, name="partner_preview"),
    path("partners/<int:pk>/edit/", views.partner_edit, name="partner_edit"),
    path("partners/<int:pk>/delete/", views.partner_delete, name="partner_delete"),

    # Locations
    path("locations/", views.location_list, name="location_list"),
    path("locations/new/", views.location_create, name="location_create"),
    path("locations/import/", views.import_csv, {"kind": "location"}, name="location_import"),
    path("locations/default-thumbnail/", views.default_thumbnail, {"kind": "location"},
         name="location_thumbnail"),
    path("locations/<int:pk>/", views.location_preview, name="location_preview"),
    path("locations/<int:pk>/edit/", views.location_edit, name="location_edit"),
    path("locations/<int:pk>/delete/", views.location_delete, name="location_delete"),
    path("locations/<int:pk>/stock/", views.location_stock, name="location_stock"),
    path("locations/<int:pk>/map/", views.location_map, name="location_map"),

    # Customers
    path("customers/", views.customer_list, name="customer_list"),
    path("customers/new/", views.customer_create, name="customer_create"),
    path("customers/import/", views.import_csv, {"kind": "customer"}, name="customer_import"),
    path("customers/default-thumbnail/", views.default_thumbnail, {"kind": "customer"},
         name="customer_thumbnail"),
    path("customers/<int:pk>/", views.customer_preview, name="customer_preview"),
    path("customers/<int:pk>/edit/", views.customer_edit, name="customer_edit"),
    path("customers/<int:pk>/delete/", views.customer_delete, name="customer_delete"),

    # Assemblies
    path("assemblies/", views.assembly_list, name="assembly_list"),
    path("assemblies/move/", views.assembly_move, name="assembly_move"),
    path("assemblies/delete/", views.assembly_bulk_delete, name="assembly_bulk_delete"),
    path("assemblies/delete/confirm/", views.assembly_bulk_delete_confirm, name="assembly_bulk_delete_confirm"),
    path("assemblies/edit/", views.assembly_bulk_edit, name="assembly_bulk_edit"),
    path("assemblies/edit/form/", views.assembly_bulk_edit_form, name="assembly_bulk_edit_form"),
    path("assemblies/new/", views.assembly_create, name="assembly_create"),
    path("assemblies/import/", views.import_csv, {"kind": "assembly"}, name="assembly_import"),
    path("assemblies/<int:pk>/", views.assembly_preview, name="assembly_preview"),
    path("assemblies/<int:pk>/edit/", views.assembly_edit, name="assembly_edit"),
    path("assemblies/<int:pk>/copy/", views.assembly_copy, name="assembly_copy"),
    path("assemblies/<int:pk>/delete/", views.assembly_delete, name="assembly_delete"),
    path("assemblies/<int:pk>/items/", views.assembly_items, name="assembly_items"),
    path("assemblies/<int:pk>/create-missing/", views.assembly_create_missing, name="assembly_create_missing"),
    path("assemblies/<int:pk>/assign-from-stock/", views.assembly_assign_from_stock,
         name="assembly_assign_from_stock"),
    path("assemblies/<int:pk>/add-candidates/", views.assembly_add_candidates, name="assembly_add_candidates"),
    path("assemblies/<int:pk>/add-item/", views.assembly_add_item, name="assembly_add_item"),
    path("assemblies/<int:pk>/remove-item/", views.assembly_remove_item, name="assembly_remove_item"),
    path("assemblies/<int:pk>/labels/", views.assembly_labels, name="assembly_labels"),
    path("assemblies/<int:pk>/maintenance/", views.target_maintenance, {"model": "assembly"},
         name="assembly_maintenance"),

    # Invoices
    path("invoices/", views.invoice_list, name="invoice_list"),
    path("invoices/download/", views.invoice_bulk_zip, name="invoice_bulk_zip"),
    path("invoices/delete/", views.invoice_bulk_delete, name="invoice_bulk_delete"),
    path("invoices/new/", views.invoice_create, name="invoice_create"),
    path("invoices/import/", views.import_csv, {"kind": "invoice"}, name="invoice_import"),
    path("invoices/default-thumbnail/", views.default_thumbnail, {"kind": "invoice"},
         name="invoice_thumbnail"),
    path("invoices/edit-multiple/form/", views.invoice_bulk_edit_form,
         name="invoice_bulk_edit_form"),
    path("invoices/edit-multiple/", views.invoice_bulk_edit, name="invoice_bulk_edit"),
    path("invoices/<int:pk>/", views.invoice_preview, name="invoice_preview"),
    path("invoices/<int:pk>/edit/", views.invoice_edit, name="invoice_edit"),
    path("invoices/<int:pk>/delete/", views.invoice_delete, name="invoice_delete"),
    path("invoices/<int:pk>/download/", views.invoice_download, name="invoice_download"),
    path("invoices/<int:pk>/lines/", views.invoice_lines, name="invoice_lines"),
    path("invoices/<int:pk>/lines/add/", views.invoice_add_line, name="invoice_add_line"),
    path("invoices/<int:pk>/lines/update/", views.invoice_update_line, name="invoice_update_line"),
    path("invoices/<int:pk>/lines/remove/", views.invoice_remove_line, name="invoice_remove_line"),
    path("invoices/<int:pk>/lines/create/", views.invoice_create_items, name="invoice_create_items"),
    path("invoices/<int:pk>/labels/", views.invoice_labels, name="invoice_labels"),

    # Order list
    path("order-list/", views.order_list, name="order_list"),
    path("assemblies/order-list/", views.order_list, {"section": "assembly"}, name="assembly_order_list"),
    path("order-list/suppliers.csv", views.order_list_suppliers_csv, name="order_list_suppliers_csv"),
    path("order-list/orders.zip", views.order_list_orders_zip, name="order_list_orders_zip"),

    # Maintenance
    path("maintenance/", views.maintenance_list, name="maintenance_list"),
    path("maintenance/delete/", views.maintenance_bulk_delete, name="maintenance_bulk_delete"),
    path("maintenance/edit-multiple/form/", views.maintenance_bulk_edit_form,
         name="maintenance_bulk_edit_form"),
    path("maintenance/edit-multiple/", views.maintenance_bulk_edit, name="maintenance_bulk_edit"),
    path("maintenance/new/", views.maintenance_create, name="maintenance_create"),
    path("maintenance/import/", views.import_csv, {"kind": "maintenance"}, name="maintenance_import"),
    path("maintenance/default-thumbnail/", views.default_thumbnail, {"kind": "maintenance"},
         name="maintenance_thumbnail"),
    path("maintenance/<int:pk>/", views.maintenance_preview, name="maintenance_preview"),
    path("maintenance/<int:pk>/edit/", views.maintenance_edit, name="maintenance_edit"),
    path("maintenance/<int:pk>/delete/", views.maintenance_delete, name="maintenance_delete"),
    path("maintenance/<int:pk>/checklist/", views.maintenance_checklist,
         name="maintenance_checklist"),

    # Users, in this namespace because the table helpers they use are.
    path("users/", views.user_list, name="user_list"),
    path("users/new/", views.user_create, name="user_create"),
    path("users/import/", views.import_csv, {"kind": "user"}, name="user_import"),
    path("users/default-thumbnail/", views.default_thumbnail, {"kind": "user"}, name="user_thumbnail"),
    path("users/<int:pk>/", views.user_preview, name="user_preview"),
    path("users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/permissions/", views.user_permissions, name="user_permissions"),
    path("users/<int:pk>/actions/", views.user_actions, name="user_actions"),
    path("users/<int:pk>/unlock/", views.user_unlock, name="user_unlock"),
    path("users/<int:pk>/two-factor-remove/", views.user_two_factor_remove, name="user_two_factor_remove"),
    path("users/<int:pk>/password-link/", views.user_password_link, name="user_password_link"),
    path("users/<int:pk>/delete/", views.user_delete, name="user_delete"),

    # Trash and custom fields
    path("trash/", views.trash_list, name="trash_list"),
    path("trash/restore/", views.trash_restore, name="trash_restore"),
    path("trash/restore/confirm/", views.trash_restore_confirm, name="trash_restore_confirm"),
    path("custom-fields/<slug:entity>/", views.field_schema_edit, name="field_schema"),

    # Assembly blueprints
    path("assembly-blueprints/", views.assembly_blueprint_list, name="assembly_blueprint_list"),
    path("assembly-blueprints/new/", views.assembly_blueprint_create, name="assembly_blueprint_create"),
    path("assembly-blueprints/import/", views.import_csv, {"kind": "assemblyblueprint"},
         name="assembly_blueprint_import"),
    path("assembly-blueprints/<int:pk>/", views.assembly_blueprint_preview, name="assembly_blueprint_preview"),
    path("assembly-blueprints/<int:pk>/edit/", views.assembly_blueprint_edit, name="assembly_blueprint_edit"),
    path("assembly-blueprints/<int:pk>/delete/", views.assembly_blueprint_delete, name="assembly_blueprint_delete"),
    path("assembly-blueprints/<int:pk>/custom-fields/", views.blueprint_custom_fields,
         {"model": "assemblyblueprint"}, name="assembly_blueprint_custom_fields"),
    path("assembly-blueprints/<int:pk>/bom/", views.assembly_blueprint_bom, name="assembly_blueprint_bom"),
    path("assembly-blueprints/<int:pk>/costing/", views.assembly_blueprint_costing, name="assembly_blueprint_costing"),
    path("assembly-blueprints/<int:pk>/suppliers.csv", views.assembly_blueprint_suppliers_csv,
         name="assembly_blueprint_suppliers_csv"),
    path("assembly-blueprints/<int:pk>/orders.zip", views.assembly_blueprint_orders_zip,
         name="assembly_blueprint_orders_zip"),
    path("assembly-blueprints/<int:pk>/items/", views.assembly_blueprint_items, name="assembly_blueprint_items"),
    path("assembly-blueprints/<int:pk>/add-material/", views.assembly_blueprint_add_material, name="assembly_blueprint_add_material"),
    path("assembly-blueprints/<int:pk>/update-material/", views.assembly_blueprint_update_material, name="assembly_blueprint_update_material"),
    path("assembly-blueprints/<int:pk>/remove-material/", views.assembly_blueprint_remove_material, name="assembly_blueprint_remove_material"),

    # Item blueprints
    path("item-blueprints/individual/", views.item_blueprint_list, {"lot": False}, name="individual_blueprint_list"),
    path("item-blueprints/lots/", views.item_blueprint_list, {"lot": True}, name="lot_blueprint_list"),
    path("item-blueprints/individual/import/", views.import_csv, {"kind": "individual_blueprints"},
         name="individual_blueprint_import"),
    path("item-blueprints/lots/import/", views.import_csv, {"kind": "lot_blueprints"},
         name="lot_blueprint_import"),
    path("item-blueprints/new/", views.item_blueprint_create, name="item_blueprint_create"),
    path("item-blueprints/<int:pk>/", views.item_blueprint_preview, name="item_blueprint_preview"),
    path("item-blueprints/<int:pk>/edit/", views.item_blueprint_edit, name="item_blueprint_edit"),
    path("item-blueprints/<int:pk>/delete/", views.item_blueprint_delete, name="item_blueprint_delete"),
    path("item-blueprints/<int:pk>/suppliers/", views.item_blueprint_suppliers,
         name="item_blueprint_suppliers"),
    path("item-blueprints/<int:pk>/custom-fields/", views.blueprint_custom_fields,
         {"model": "itemblueprint"}, name="item_blueprint_custom_fields"),

    # Items. Printed QR labels point at items/<id>/, so the shared item routes must not move.
    path("items/individual/", views.item_list, {"lot": False}, name="individual_item_list"),
    path("items/individual/new/", views.item_create, {"lot": False}, name="individual_item_create"),
    path("items/individual/import/", views.import_csv, {"kind": "individual"},
         name="individual_item_import"),
    path("items/lots/", views.item_list, {"lot": True}, name="lot_item_list"),
    path("items/lots/new/", views.item_create, {"lot": True}, name="lot_item_create"),
    path("items/lots/import/", views.import_csv, {"kind": "lot"}, name="lot_item_import"),
    path("items/move/", views.item_move, name="item_move"),
    path("items/delete/", views.item_bulk_delete, name="item_bulk_delete"),
    path("items/edit/", views.item_bulk_edit, name="item_bulk_edit"),
    path("items/edit/form/", views.item_bulk_edit_form, name="item_bulk_edit_form"),
    path("items/<int:pk>/", views.item_preview, name="item_preview"),
    path("items/<int:pk>/adjust/", views.item_adjust, name="item_adjust"),
    path("items/<int:pk>/edit/", views.item_edit, name="item_edit"),
    path("items/<int:pk>/maintenance/", views.target_maintenance, {"model": "item"},
         name="item_maintenance"),
    path("items/<int:pk>/delete/", views.item_delete, name="item_delete"),
]

# History, Gallery and Files for every entity
for _path, _model, _name in views.ENTITY_PAGES:
    urlpatterns += [
        path(f"{_path}/<int:pk>/history/", views.entity_history_page, {"model": _model},
             name=f"{_name}_history"),
        path(f"{_path}/<int:pk>/gallery/", views.entity_gallery, {"model": _model},
             name=f"{_name}_gallery"),
        path(f"{_path}/<int:pk>/gallery/upload/", views.entity_gallery_upload, {"model": _model},
             name=f"{_name}_gallery_upload"),
        path(f"{_path}/<int:pk>/gallery/delete/", views.entity_gallery_delete, {"model": _model},
             name=f"{_name}_gallery_delete"),
        path(f"{_path}/<int:pk>/gallery/download/", views.entity_gallery_zip, {"model": _model},
             name=f"{_name}_gallery_zip"),

        # Through the row, not media/: a gallery picture is checked against its entity on every fetch.
        path(f"{_path}/<int:pk>/gallery/<int:image_id>/", views.entity_gallery_image,
             {"model": _model}, name=f"{_name}_gallery_image"),
        path(f"{_path}/<int:pk>/gallery/<int:image_id>/thumb/", views.entity_gallery_thumb,
             {"model": _model}, name=f"{_name}_gallery_thumb"),
        path(f"{_path}/<int:pk>/gallery/<int:image_id>/download/", views.entity_gallery_download,
             {"model": _model}, name=f"{_name}_gallery_download"),
        path(f"{_path}/<int:pk>/files/", views.entity_files, {"model": _model},
             name=f"{_name}_files"),
        path(f"{_path}/<int:pk>/files/upload/", views.entity_files_upload, {"model": _model},
             name=f"{_name}_files_upload"),
        path(f"{_path}/<int:pk>/files/delete/", views.entity_files_delete, {"model": _model},
             name=f"{_name}_files_delete"),
        path(f"{_path}/<int:pk>/files/download/", views.entity_files_zip, {"model": _model},
             name=f"{_name}_files_zip"),
        path(f"{_path}/<int:pk>/files/<int:file_id>/download/", views.entity_file_download,
             {"model": _model}, name=f"{_name}_file_download"),
    ]
