"""Onbekende streepjescode opzoeken: eerst ScanDex, dan UPCitemdb.

Staat alleen aan met SCANDEX_TOKEN bij de container. Alleen de streepjescode wordt verstuurd.
"""
import json
import logging
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

import excel
import igdb

SCANDEX_URL = "https://scandex.gamery.app/api/v2/lookup?"
UPC_URL = "https://api.upcitemdb.com/prod/trial/lookup?"
UPC_SEARCH_URL = "https://api.upcitemdb.com/prod/trial/search?"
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


class Full(Exception):
    """De gratis daglimiet van UPCitemdb is op."""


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
        if error.code == 429:
            raise Full from None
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
    except (Refused, Full, KeyError, IndexError, TypeError):
        return None
    return {"name": name, "platform": _platform(name), "source": "UPCitemdb"}


def _words(text):
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c) and c not in "'\u2019")
    return re.findall(r"[a-z0-9]+", text)


def _platform(name):
    words = f" {' '.join(_words(name))} "
    return next((key for text, key in NAMES if f" {text} " in words), None)


def search(title, platform):
    """Mogelijke codes bij een game, op naam gezocht. De gebruiker kiest zelf."""
    key = igdb.tight(platform)
    long_name = next((text for text, found in NAMES if found == key), platform or "")
    query = {"s": f"{title} {long_name}".strip(), "type": "product", "match_mode": 0}
    data = _get(UPC_SEARCH_URL + urllib.parse.urlencode(query))
    wanted, results = set(_words(title)), {}
    for item in (data or {}).get("items") or []:
        name = str(item.get("title") or "")[:200]
        code = excel.clean_barcode(item.get("ean") or item.get("upc") or "")
        # Alle woorden van de titel moeten erin staan, en niet duidelijk een ander platform.
        if code and wanted <= set(_words(name)) and _platform(name) in (None, key):
            results.setdefault(code, {"code": code, "name": name})
    # Codes met een 0 vooraan zijn vaak Amerikaans: die achteraan.
    return sorted(results.values(), key=lambda r: r["code"].startswith("0"))[:8]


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
