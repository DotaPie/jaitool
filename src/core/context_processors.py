# ---------------------------------------------------------------------------
# What every template sees, settings only: the error pages render through this, with no database.
# ---------------------------------------------------------------------------
from django.conf import settings


def app(request):
    return {"REPO_URL": f"https://github.com/{settings.GITHUB_REPO}"}
