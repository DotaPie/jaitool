# ---------------------------------------------------------------------------
# The Overview's events, and the level System settings shows each one at.
# High and low priority put a card on the Attention tab, info on Ongoing, none nowhere.
# A key overview_levels lacks takes the default here, so a new event needs no data migration.
# ---------------------------------------------------------------------------
from django.utils.translation import gettext_lazy as _

NONE, INFO, LOW, HIGH = "none", "info", "low", "high"

LEVELS = [(NONE, _("None")), (INFO, _("Info")), (LOW, _("Low priority")), (HIGH, _("High priority"))]

WHERE = {NONE: _("Hidden"), INFO: _("Ongoing"), LOW: _("Attention"), HIGH: _("Attention")}

# (list, admin only, events). The order is the settings tab's, and each Overview tab's within a level.
GROUPS = [
    (_("Individual items"), False, [
        ("faulty", _("Faulty"), LOW),
        ("reserved", _("Reserved"), NONE),
        ("retired", _("Retired"), NONE),
        ("item_off_site", _("Assigned to non-warehouse location"), NONE),
        ("held_by_users", _("Assigned to user"), NONE),
        ("overdue", _("Overdue"), LOW),
    ]),
    (_("Individual items - Blueprints"), False, [
        ("out_of_stock_individual", _("None in stock"), HIGH),
        ("below_min_individual", _("Not enough in stock"), LOW),
        ("no_supplier_individual", _("No supplier"), LOW),
    ]),
    (_("Lot items"), False, [
        ("empty_lots", _("Empty"), NONE),
    ]),
    (_("Lot items - Blueprints"), False, [
        ("out_of_stock_lot", _("None in stock"), HIGH),
        ("below_min_lot", _("Not enough in stock"), LOW),
        ("no_supplier_lot", _("No supplier"), LOW),
    ]),
    (_("Assemblies"), False, [
        ("halted", _("Halted"), HIGH),
        ("pending_complete", _("Pending complete"), LOW),
        ("awaiting_test", _("Completed"), INFO),
        ("in_progress", _("In progress"), INFO),
        ("not_started", _("Not started"), NONE),
        ("assembly_held_by_users", _("Assigned to user"), NONE),
        ("assembly_overdue", _("Overdue"), LOW),
    ]),
    (_("Assemblies - Blueprints"), False, [
        ("out_of_stock_build", _("None available to build"), HIGH),
        ("below_min_build", _("Not enough available to build"), LOW),
    ]),
    (_("Invoices"), False, [
        ("unpaid", _("Unpaid"), LOW),
        ("received_missing", _("Received (invoice missing)"), LOW),
        ("in_transit", _("In transit"), INFO),
    ]),
    (_("Maintenance"), False, [
        ("ready_to_close", _("Ready to close"), LOW),
        ("closed_open_tasks", _("Completed with open tasks"), LOW),
        ("maintenance_in_progress", _("In progress"), INFO),
        ("maintenance_planned", _("Planned"), NONE),
    ]),
    (_("System"), True, [
        ("backups", _("No recent backup"), HIGH),
        ("scheduler", _("Scheduler not running"), HIGH),
        ("update", _("Update available"), LOW),
    ]),
]

EVENTS = [event for _group, _admin, events in GROUPS for event in events]

LABELS = {key: label for key, label, _default in EVENTS}
GROUP_OF = {key: group for group, _admin, events in GROUPS for key, _label, _default in events}


def levels(settings_obj):
    picked = settings_obj.overview_levels or {}
    known = {key for key, _label in LEVELS}
    return {key: picked[key] if picked.get(key) in known else default
            for key, _label, default in EVENTS}
