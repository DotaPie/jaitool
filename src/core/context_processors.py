# ---------------------------------------------------------------------------
# What every template sees, settings only: the error pages render through this, with no database.
# ---------------------------------------------------------------------------
import re

from django.conf import settings

# A release opens the docs of its own version, any other build those of the latest release.
_DOCS_VERSION = settings.APP_VERSION if re.fullmatch(r"\d+\.\d+\.\d+", settings.APP_VERSION) else "latest"
DOCS_URL = f"https://jaitool.com/documentation/{_DOCS_VERSION}/"

# The pages whose address the docs do not follow.
_DOCS_PAGES = {"home": "overview/", "field_schema": "inventory/custom-fields/#section",
               "assembly_order_list": "inventory/order-list/#assemblies"}

# The tabs every record has, described once on the docs' Records page.
_RECORD_TABS = {"edit", "history", "gallery", "files"}


# The docs' pages follow the app's addresses with the record id dropped; a record tab is a heading there.
def _docs_page(request):
    match = request.resolver_match
    if match and match.url_name in _DOCS_PAGES:
        return DOCS_URL + _DOCS_PAGES[match.url_name]
    parts = [p for p in request.path_info.split("/") if p]
    for i, part in enumerate(parts):
        if part.isdigit():
            tab = parts[i + 1] if i + 1 < len(parts) else "overview"
            page = "basics/records" if tab in _RECORD_TABS else "/".join(parts[:i])
            return f"{DOCS_URL}{page}/#{tab}"
    if parts and parts[-1] == "new":
        return f"{DOCS_URL}{'/'.join(parts[:-1])}/#new"
    return DOCS_URL + "".join(p + "/" for p in parts)


def app(request):
    return {"REPO_URL": f"https://github.com/{settings.GITHUB_REPO}", "DOCS_URL": DOCS_URL,
            "DOCS_PAGE": _docs_page(request)}
