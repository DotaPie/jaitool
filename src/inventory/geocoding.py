# ---------------------------------------------------------------------------
# Address to coordinates and back, for the location map.
# The only server-side call to the internet, so every failure becomes a status and a lookup never raises.
# Nothing is written back to the row: a looked-up coordinate is a third party's opinion.
# Answers live in the "geocode" database cache, shared by every worker and kept across restarts.
# A found answer is kept until its query changes; anything else is asked again after RETRY_SECONDS.
# ---------------------------------------------------------------------------
from __future__ import annotations

import hashlib
import json
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import caches

# Short, but not zero: a failing lookup holds the page for the whole timeout, and Nominatim allows one request a second.
RETRY_SECONDS = 5 * 60

FOUND = "found"
MISSING = "missing"  # Nominatim answered and knows no such place
FAILED = "failed"  # no usable answer: timeout, network, HTTP error, rate limit


def enabled():
    return bool(getattr(settings, "MAP_GEOCODING", False))


def _cache_key(kind, value):
    # Hashed: memcached rejects spaces and control characters, and a long address trips the length limit.
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]
    return f"geocode:{kind}:{digest}"


def _remember(key, status, value=None):
    caches["geocode"].set(key, (status, value), None if status == FOUND else RETRY_SECONDS)
    return status, value


def _get(path, params):
    base = settings.MAP_GEOCODER_URL.rstrip("/")
    url = f"{base}/{path}?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={
        "User-Agent": settings.MAP_GEOCODER_AGENT,
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=settings.MAP_GEOCODER_TIMEOUT) as response:
            return json.load(response)
    except (urllib.error.URLError, ValueError, TimeoutError, OSError):
        # Broad and silent on purpose: a map without a pin is a working page, a raise here a 500.
        return None


# Returns (status, (latitude, longitude) or None); the status is None when nothing was asked.
def forward(address):
    address = (address or "").strip()
    if not address or not enabled():
        return None, None
    key = _cache_key("fwd", address)
    hit = caches["geocode"].get(key)
    if hit is not None:
        return hit
    data = _get("search", {"q": address, "format": "json", "limit": 1})
    if not isinstance(data, list):
        return _remember(key, FAILED)
    if not data:
        return _remember(key, MISSING)
    try:
        found = (float(data[0]["lat"]), float(data[0]["lon"]))
    except (KeyError, TypeError, ValueError):
        return _remember(key, FAILED)
    return _remember(key, FOUND, found)


def forget(address):
    caches["geocode"].delete(_cache_key("fwd", (address or "").strip()))


def reverse(latitude, longitude):
    if latitude is None or longitude is None or not enabled():
        return None

    # 5 decimals is ~1 m: precise enough to be the same place, coarse enough to share a cache entry.
    query = f"{float(latitude):.5f},{float(longitude):.5f}"
    key = _cache_key("rev", query)
    hit = caches["geocode"].get(key)
    if hit is not None:
        return hit[1]
    data = _get("reverse", {"lat": f"{float(latitude):.6f}", "lon": f"{float(longitude):.6f}",
                            "format": "json", "zoom": "18"})
    if not isinstance(data, dict):
        return _remember(key, FAILED)[1]
    name = data.get("display_name")
    if isinstance(name, str) and name.strip():
        return _remember(key, FOUND, name.strip())[1]
    return _remember(key, MISSING)[1]
