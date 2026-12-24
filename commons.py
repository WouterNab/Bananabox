"""Foto's van hardware zoeken op Wikimedia Commons (geen sleutel nodig)."""
import html
import json
import re
import urllib.parse
import urllib.request

API_URL = "https://commons.wikimedia.org/w/api.php"
AGENT = "Bananabox/1.0 (https://github.com/WouterNab/Bananabox)"
# Commons is Engelstalig.
COLORS = {"zwart": "black", "wit": "white", "grijs": "gray", "zilver": "silver", "rood": "red",
          "blauw": "blue", "groen": "green", "geel": "yellow", "paars": "purple", "roze": "pink",
          "oranje": "orange", "goud": "gold", "transparant": "transparent", "bruin": "brown"}
NAMES = {"ps1": "PlayStation", "ps2": "PlayStation 2", "ps3": "PlayStation 3",
         "ps4": "PlayStation 4", "ps5": "PlayStation 5", "psp": "PlayStation Portable",
         "ps vita": "PlayStation Vita", "n64": "Nintendo 64", "gb": "Game Boy",
         "gbc": "Game Boy Color", "gba": "Game Boy Advance", "ds": "Nintendo DS",
         "3ds": "Nintendo 3DS", "wii": "Wii", "switch": "Nintendo Switch",
         "sega md": "Sega Mega Drive", "sega dc": "Dreamcast", "sega ms": "Master System"}


class CommonsError(Exception):
    """Melding die aan de gebruiker getoond mag worden."""


def suggestion(name, platform, color, kind):
    """Voorstel voor de zoekterm."""
    words = name or platform or ""
    words = NAMES.get(words.lower(), words)
    full = NAMES.get((platform or "").lower(), platform or "")
    if full and kind != "Console" and full.lower() not in words.lower():
        words = f"{full} {words}"
    if kind == "Controller" and "controller" not in words.lower():
        words += " controller"
    color = COLORS.get((color or "").strip().lower(), color or "")
    return f"{words} {color}".strip()


def _http(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(3_000_000)


def _plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", value or "")).strip()[:120]


def _query(**params):
    params.update(action="query", format="json", prop="imageinfo",
                  iiprop="url|extmetadata|mime", iiurlwidth=500)
    try:
        data = json.loads(_http(API_URL + "?" + urllib.parse.urlencode(params)))
    except (OSError, ValueError):
        raise CommonsError("Wikimedia Commons is niet bereikbaar. Probeer het later opnieuw.") from None
    pages = sorted(data.get("query", {}).get("pages", {}).values(),
                   key=lambda p: p.get("index", 0))
    results = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        thumb = info.get("thumburl", "")
        if (info.get("mime") not in ("image/jpeg", "image/png")
                or not thumb.startswith("https://upload.wikimedia.org/")):
            continue
        meta = info.get("extmetadata", {})
        artist = _plain(meta.get("Artist", {}).get("value")) or "onbekende maker"
        license_name = _plain(meta.get("LicenseShortName", {}).get("value"))
        results.append({"title": page["title"], "thumb": thumb,
                        "credit": ", ".join(x for x in (artist, license_name) if x)
                                  + " (Wikimedia Commons)"})
    return results


def search(term):
    return _query(generator="search", gsrnamespace=6, gsrlimit=12,
                  gsrsearch=f"{term} filetype:bitmap")


def fetch(title):
    """Haalt de gekozen foto op. Het adres komt altijd van Commons zelf, nooit van de browser."""
    results = _query(titles=title)
    if not results:
        raise CommonsError("Deze foto is niet beschikbaar.")
    try:
        image = _http(results[0]["thumb"])
    except OSError:
        raise CommonsError("De foto kon niet worden opgehaald.") from None
    if image_type(image) is None or len(image) > 1_500_000:
        raise CommonsError("Dit bestand is niet bruikbaar, kies een andere foto.")
    return image, results[0]["credit"]


def image_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None
