# ---------------------------------------------------------------------------
# The questions a popup asks about a count the browser fills in: {n} is the ticked rows or a typed amount.
# Each is a whole sentence per noun, since a language may change more than the noun with the count.
# ---------------------------------------------------------------------------
import json

from django import template
from django.utils.translation import ngettext

from core import plurals

register = template.Library()

QUESTIONS = {
    "delete_items": lambda n: ngettext("Delete {n} item?", "Delete {n} items?", n),
    "delete_lots": lambda n: ngettext("Delete {n} lot?", "Delete {n} lots?", n),
    "delete_invoices": lambda n: ngettext("Delete {n} invoice?", "Delete {n} invoices?", n),
    "delete_maintenance": lambda n: ngettext(
        "Delete {n} maintenance record?", "Delete {n} maintenance records?", n),
    "delete_files": lambda n: ngettext("Delete {n} file?", "Delete {n} files?", n),
    "delete_images": lambda n: ngettext("Delete {n} image?", "Delete {n} images?", n),
    "assign_items": lambda n: ngettext("Assign {n} item", "Assign {n} items", n),
    "assign_lots": lambda n: ngettext("Assign {n} lot", "Assign {n} lots", n),
    "assign_assemblies": lambda n: ngettext("Assign {n} assembly", "Assign {n} assemblies", n),
    "remove_items": lambda n: ngettext("Remove {n} item?", "Remove {n} items?", n),
    "remove_blueprints": lambda n: ngettext("Remove {n} blueprint?", "Remove {n} blueprints?", n),
    "create_items": lambda n: ngettext("Create {n} item?", "Create {n} items?", n),
}


@register.simple_tag
def count_forms(key):
    return json.dumps(plurals.forms(QUESTIONS[key]), ensure_ascii=False)
