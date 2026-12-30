"""Onbekende streepjescode opzoeken: eerst ScanDex, dan UPCitemdb.

Staat alleen aan met SCANDEX_TOKEN bij de container. Alleen de streepjescode wordt verstuurd.
"""
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request

import igdb

SCANDEX_URL = "https://scandex.gamery.app/api/v2/lookup?"
UPC_URL = "https://api.upcitemdb.com/prod/trial/lookup?"
PLATFORM_KEYS = {number: key for key, number in igdb.PLATFORMS.items()}
# Zo staan platforms in productnamen van webwinkels; langste namen eerst.
NAMES = (("playstation 5", "ps5"), ("playstation 4", "ps4"), ("playstation 3", "ps3"),
         ("playstation 2", "ps2"), ("playstation vita", "psvita"), ("playstation portable", "psp"),
         ("xbox series", "xboxseries"), ("xbox one", "xboxone"), ("xbox 360", "xbox360"),
         ("nintendo switch", "switch"), ("wii u", "wiiu"), ("nintendo 3ds", "3ds"),
         ("nintendo ds", "ds"), ("gamecube", "gamecube"), ("nintendo 64", "n64"),
         ("ps5", "ps5"), ("ps4", "ps4"), ("ps3", "ps3"), ("ps2", "ps2"), ("psp", "psp"),
         ("switch", "switch"), ("wii", "wii"), ("xbox", "xbox"))
_cache = {}
log = logging.getLogger(__name__)


class Refused(Exception):
    """ScanDex accepteert de sleutel niet."""


def token():
    return os.environ.get("SCANDEX_TOKEN", "").strip()


def _get(url, headers=None):
    """JSON ophalen; None bij 'onbekend' of als de dienst niet bereikbaar is."""
    request = urllib.request.Request(url, headers={"User-Agent": "Bananabox", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.loads(response.read(500_000))
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise Refused from None
        if error.code != 404:
            log.warning("Streepjescode opzoeken: foutcode %s", error.code)
    except (OSError, ValueError) as error:
        log.warning("Streepjescode opzoeken mislukt: %s", type(error).__name__)
    return None


def _scandex(code):
    url = SCANDEX_URL + urllib.parse.urlencode({"value": code})
    try:
        data = _get(url, {"Authorization": token()})
    except Refused:  # de documentatie noemt geen voorvoegsel; probeer ook 'Bearer'
        data = _get(url, {"Authorization": "Bearer " + token()})
    if not isinstance(data, dict):
        return None
    meta = data.get("igdb_metadata") or {}
    platform = meta.get("platform") or {}
    name = meta.get("name") or data.get("title")
    if not name:
        return None
    number = platform.get("id") or meta.get("platform_id")
    return {"name": str(name)[:200], "platform": PLATFORM_KEYS.get(number), "source": "ScanDex"}


def _upcitemdb(code):
    try:
        data = _get(UPC_URL + urllib.parse.urlencode({"upc": code}))
        name = str(data["items"][0]["title"])[:200]
    except (Refused, KeyError, IndexError, TypeError):
        return None
    words = " ".join(re.findall(r"[a-z0-9]+", name.lower()))
    platform = next((key for text, key in NAMES if f" {text} " in f" {words} "), None)
    return {"name": name, "platform": platform, "source": "UPCitemdb"}


def lookup(code):
    """{name, platform, source} of None. Gevonden codes worden onthouden."""
    if code in _cache:
        return _cache[code]
    refused = False
    try:
        found = _scandex(code)
    except Refused:
        found, refused = None, True
    found = found or _upcitemdb(code)
    if found:
        if len(_cache) >= 2000:
            _cache.clear()
        _cache[code] = found
    elif refused:
        raise Refused
    return found
