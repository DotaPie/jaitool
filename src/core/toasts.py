# ---------------------------------------------------------------------------
# Toasts: one short heading ("Item deleted"), with no sentence after it and no closing dot.
# Use ok() and fail(), never messages.* directly.
# A view answering with an HTMX fragment must include _toasts_oob.html.
# Without it, its message waits in the session until the next full page load.
# ---------------------------------------------------------------------------
from django.contrib import messages


def ok(request, heading):
    messages.success(request, heading)


def fail(request, heading):
    messages.error(request, heading)
