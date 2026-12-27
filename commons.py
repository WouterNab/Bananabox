"""Foto's van hardware zoeken op Wikimedia Commons (geen sleutel nodig)."""
import html
import json
import re
import time
import urllib.parse
import urllib.request

from i18n import t

API_URL = "https://commons.wikimedia.org/w/api.php"
IMAGE_HOSTS = ("https://thumb.wikimedia.org/", "https://upload.wikimedia.org/")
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


def expand(text):
    """'PS2 Slim' -> 'PlayStation 2 Slim': op Commons staan de volledige namen."""
    lower = (text or "").strip().lower()
    for short in sorted(NAMES, key=len, reverse=True):
        if lower == short or lower.startswith(short + " "):
            return NAMES[short] + text.strip()[len(short):]
    return (text or "").strip()


def color_words(color):
    color = (color or "").strip().lower()
    return {color, COLORS.get(color, color)} - {""}


def suggestion(name, platform, color, kind):
    """Voorstel voor de zoekterm."""
    words = expand(name or platform)
    full = expand(platform)
    if full and kind != "Console" and full.lower() not in words.lower():
        words = f"{full} {words}"
    if kind == "Controller" and "controller" not in words.lower():
        words += " controller"
    color = COLORS.get((color or "").strip().lower(), color or "")
    return f"{words} {color}".strip()


def alternatives(name, platform, kind):
    """Ruimere zoektermen voor als het voorstel te weinig oplevert."""
    extra = {"Console": "console", "Controller": "controller"}.get(kind, "")
    broad = f"{expand(platform)} {extra}".strip() if platform else ""
    return [expand(name), broad]


def without_colors(term):
    colors = set(COLORS) | set(COLORS.values())
    return " ".join(w for w in term.split() if w.lower() not in colors)


def _http(url):
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(3_000_000)


def _plain(value):
    return html.unescape(re.sub(r"<[^>]*>", "", value or "")).strip()[:120]


def _query(**params):
    params.update(action="query", format="json", prop="imageinfo",
                  iiprop="url|extmetadata|mime", iiurlwidth=500)
    url = API_URL + "?" + urllib.parse.urlencode(params)
    for attempt in range(3):
        try:
            data = json.loads(_http(url))
        except (OSError, ValueError):
            data = None
        # Bij drukte geeft Commons een foutmelding terug; dat is iets anders dan 'niets gevonden'.
        if data is not None and "error" not in data:
            break
        if attempt == 2:
            raise CommonsError("Wikimedia Commons is druk of niet bereikbaar. "
                               "Probeer het over een minuut opnieuw.")
        time.sleep(2 * (attempt + 1))
    pages = sorted(data.get("query", {}).get("pages", {}).values(),
                   key=lambda p: p.get("index", 0))
    results = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        thumb = info.get("thumburl", "")
        if (info.get("mime") not in ("image/jpeg", "image/png")
                or not thumb.startswith(IMAGE_HOSTS)):
            continue
        meta = info.get("extmetadata", {})
        artist = _plain(meta.get("Artist", {}).get("value")) or t("onbekende maker")
        license_name = _plain(meta.get("LicenseShortName", {}).get("value"))
        results.append({"title": page["title"], "thumb": thumb,
                        "credit": ", ".join(x for x in (artist, license_name) if x)
                                  + " (Wikimedia Commons)"})
    return results


def search(term, fallbacks=(), color=None, wanted=8):
    """Zoekt eerst op de term, daarna ruimer. Foto's met de kleur in de naam komen vooraan.

    Commons noemt de kleur zelden in de titel, dus zonder kleur levert veel meer op.
    """
    results, seen, tried = [], set(), set()
    for attempt in (term, without_colors(term), *map(without_colors, fallbacks)):
        key = attempt.lower().strip()
        if not key or key in tried:
            continue
        tried.add(key)
        try:
            found = _query(generator="search", gsrnamespace=6, gsrlimit=12,
                           gsrsearch=f"{attempt} filetype:bitmap")
        except CommonsError:
            if results:
                break
            raise
        results += [r for r in found if r["title"] not in seen]
        seen.update(r["title"] for r in found)
        if len(results) >= wanted:
            break
    colors = color_words(color)
    # Pictogrammen en logo's achteraan, daarbinnen de gevraagde kleur vooraan.
    results.sort(key=lambda r: (bool(re.search(r"icon|logo", r["title"], re.I)),
                                not any(c in r["title"].lower() for c in colors)))
    return results[:16]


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
