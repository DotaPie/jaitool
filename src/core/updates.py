# ---------------------------------------------------------------------------
# The Overview's update check: the newest GitHub release of GITHUB_REPO against APP_VERSION.
# Switched off in System settings, nothing is fetched and the answer is "off".
# Every failure is the one answer "unreachable", and a check never raises.
# The answer is cached per process; GitHub's anonymous limit is 60 requests an hour per address.
# ---------------------------------------------------------------------------
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from django.conf import settings
from django.core.cache import cache

from .models import SystemSettings

CACHE_KEY = "updates:latest"
HIT_SECONDS = 12 * 60 * 60
MISS_SECONDS = 60 * 60
TIMEOUT = 4.0

OFF, UNREACHABLE, OK = "off", "unreachable", "ok"


def _parse(tag):
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (tag or "").strip())
    return tuple(int(p) for p in m.group(1).split(".")) if m else None


def _fetch():
    url = f"https://api.github.com/repos/{settings.GITHUB_REPO}/releases/latest"
    request = urllib.request.Request(url, headers={
        # GitHub refuses a request with no User-Agent.
        "User-Agent": f"JAITool/{settings.APP_VERSION}",
        "Accept": "application/vnd.github+json",
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            data = json.load(response)
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        return None
    tag = data.get("tag_name") if isinstance(data, dict) else None
    if not isinstance(tag, str) or not tag.strip():
        return None
    return {"version": tag.strip(), "url": str(data.get("html_url") or "")}


def enabled():
    return SystemSettings.load().update_check_enabled


def cached():
    if enabled() and cache.get(CACHE_KEY) is None:
        return None
    return latest()


def latest():
    if not enabled():
        return {"state": OFF, "version": "", "url": "", "newer": False}
    found = cache.get(CACHE_KEY)
    if found is None:
        # A miss is cached as False too, or every Overview visit would wait out the timeout again.
        found = _fetch() or False
        cache.set(CACHE_KEY, found, HIT_SECONDS if found else MISS_SECONDS)
    if not found:
        return {"state": UNREACHABLE, "version": "", "url": "", "newer": False}
    mine, theirs = _parse(settings.APP_VERSION), _parse(found["version"])
    return {"state": OK, "version": found["version"], "url": found["url"],
            "newer": bool(mine and theirs and theirs > mine)}
