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
    "delete_items": lambda n: ngettext("Do you want to delete {n} item?", "Do you want to delete {n} items?", n),
    "delete_lots": lambda n: ngettext("Do you want to delete {n} lot?", "Do you want to delete {n} lots?", n),
    "delete_invoices": lambda n: ngettext(
        "Do you want to delete {n} invoice?", "Do you want to delete {n} invoices?", n),
    "delete_maintenance": lambda n: ngettext(
        "Do you want to delete {n} maintenance record?", "Do you want to delete {n} maintenance records?", n),
    "delete_files": lambda n: ngettext("Do you want to delete {n} file?", "Do you want to delete {n} files?", n),
    "delete_images": lambda n: ngettext("Do you want to delete {n} image?", "Do you want to delete {n} images?", n),
    "assign_items": lambda n: ngettext(
        "Where do you want to assign {n} item?", "Where do you want to assign {n} items?", n),
    "assign_lots": lambda n: ngettext(
        "Where do you want to assign {n} lot?", "Where do you want to assign {n} lots?", n),
    "assign_assemblies": lambda n: ngettext(
        "Where do you want to assign {n} assembly?", "Where do you want to assign {n} assemblies?", n),
    "assign_skipped": lambda n: ngettext(
        "{n} item is in an assembly and will not be assigned.",
        "{n} items are in an assembly and will not be assigned.", n),
    "remove_items": lambda n: ngettext("Do you want to remove {n} item?", "Do you want to remove {n} items?", n),
    "remove_blueprints": lambda n: ngettext(
        "Do you want to remove {n} blueprint?", "Do you want to remove {n} blueprints?", n),
    "create_items": lambda n: ngettext("Do you want to create {n} item?", "Do you want to create {n} items?", n),
}


@register.simple_tag
def count_forms(key):
    return json.dumps(plurals.forms(QUESTIONS[key]), ensure_ascii=False)
