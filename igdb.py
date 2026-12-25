"""Cover art ophalen bij IGDB (via een eigen Twitch-sleutel)."""
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

TOKEN_URL = "https://id.twitch.tv/oauth2/token"
API_URL = "https://api.igdb.com/v4/"
IMAGE_URL = "https://images.igdb.com/igdb/image/upload/t_cover_big/{}.jpg"

# Platformnaam uit de collectie (zonder spaties/leestekens) -> IGDB-platformnummer.
PLATFORMS = {
    "nes": 18, "snes": 19, "n64": 4, "gamecube": 21, "wii": 5, "wiiu": 41, "switch": 130,
    "gb": 33, "gbc": 22, "gba": 24, "ds": 20, "3ds": 37,
    "ps1": 7, "ps2": 8, "ps3": 9, "ps4": 48, "ps5": 167, "psp": 38, "psvita": 46,
    "xbox": 11, "xbox360": 12, "xboxone": 49, "xboxseries": 169, "pc": 6,
    "segamd": 29, "segams": 64, "segagg": 35, "segasaturn": 32, "segadc": 23,
    "atari2600": 59,
}


class IgdbError(Exception):
    """Melding die aan de gebruiker getoond mag worden."""


_lock = threading.Lock()
_token = {"value": None, "expires": 0}
_last_call = 0.0


def configured():
    return bool(os.environ.get("IGDB_CLIENT_ID", "").strip()
                and os.environ.get("IGDB_CLIENT_SECRET", "").strip())


def tight(text):
    text = unicodedata.normalize("NFD", (text or "").lower().replace("&", "and"))
    return "".join(c for c in text if c.isalnum())


def _http(url, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.read(3_000_000)


def _get_token():
    if _token["value"] and time.time() < _token["expires"]:
        return _token["value"]
    body = urllib.parse.urlencode({
        "client_id": os.environ["IGDB_CLIENT_ID"].strip(),
        "client_secret": os.environ["IGDB_CLIENT_SECRET"].strip(),
        "grant_type": "client_credentials"}).encode()
    try:
        data = json.loads(_http(TOKEN_URL, body))
    except urllib.error.HTTPError as error:
        if error.code in (400, 401, 403):
            raise IgdbError("Twitch weigert de sleutel. Controleer IGDB_CLIENT_ID en "
                            "IGDB_CLIENT_SECRET.") from None
        raise
    _token.update(value=data["access_token"], expires=time.time() + data["expires_in"] - 60)
    return _token["value"]


def _query(query, endpoint="games"):
    """Maximaal ongeveer 3 aanvragen per seconde (IGDB staat er 4 toe)."""
    global _last_call
    for attempt in range(3):
        with _lock:
            token = _get_token()
            time.sleep(max(0, _last_call + 0.3 - time.time()))
            _last_call = time.time()
        try:
            return json.loads(_http(API_URL + endpoint, query.encode(), {
                "Client-ID": os.environ["IGDB_CLIENT_ID"].strip(),
                "Authorization": f"Bearer {token}"}))
        except urllib.error.HTTPError as error:
            if error.code == 401:
                _token["value"] = None
            elif error.code != 429:
                raise IgdbError(f"IGDB geeft een foutmelding ({error.code}).") from None
            time.sleep(1 + attempt)
    raise IgdbError("IGDB is tijdelijk niet bereikbaar. Probeer het later opnieuw.")


def search(title, platform=None):
    """Kandidaten met een cover, eventueel beperkt tot het platform."""
    term = re.sub(r'["\\;]', " ", title).strip()
    if not term:
        return []
    where = "cover != null"
    platform_id = PLATFORMS.get(tight(platform))
    if platform_id:
        where += f" & platforms = ({platform_id})"
    try:
        rows = _query(f'search "{term}"; fields name,alternative_names.name,cover.image_id,'
                      f'first_release_date; where {where}; limit 12;')
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise IgdbError("IGDB is niet bereikbaar. Heeft de container internet?") from None
    results = []
    for row in rows:
        image = (row.get("cover") or {}).get("image_id")
        if image:
            released = row.get("first_release_date")
            results.append({
                "name": row.get("name", ""),
                "names": [row.get("name", "")]
                         + [a.get("name", "") for a in row.get("alternative_names", [])],
                "year": time.gmtime(released).tm_year if released and released > 0 else None,
                "image": image})
    return results


def _ask(query, endpoint="games"):
    try:
        return _query(query, endpoint)
    except (urllib.error.URLError, TimeoutError, ValueError):
        raise IgdbError("IGDB is niet bereikbaar. Heeft de container internet?") from None


def find_series(name):
    term = re.sub(r'["\\;*]', " ", name).strip()
    if not term:
        return []
    rows = _ask(f'fields name,games; where name ~ *"{term}"*; limit 20;', "collections")
    found = [{"id": r["id"], "name": r.get("name", ""), "games": len(r.get("games", []))}
             for r in rows if r.get("games")]
    # Exact dezelfde naam eerst, daarna de grootste reeks.
    return sorted(found, key=lambda s: (tight(s["name"]) != tight(term), -s["games"]))


def series_games(series_id):
    """Hoofdgames van een reeks: zonder andere edities, uitbreidingen en dergelijke."""
    rows = _ask("fields name,alternative_names.name,first_release_date; "
                f"where collections = ({int(series_id)}) & version_parent = null & parent_game = null; "
                "sort first_release_date asc; limit 500;")
    result = []
    for row in rows:
        released = row.get("first_release_date")
        result.append({
            "name": row.get("name", ""),
            "names": [row.get("name", "")]
                     + [a.get("name", "") for a in row.get("alternative_names", [])],
            "year": time.gmtime(released).tm_year if released and released > 0 else None,
            "upcoming": bool(released and released > time.time())})
    return result


def best_match(title, platform):
    """Alleen automatisch kiezen bij een bekend platform en exact dezelfde titel."""
    if tight(platform) not in PLATFORMS:
        return None
    wanted = {tight(title), tight(re.sub(r"\(.*?\)|\[.*?\]", "", title))} - {""}
    results = search(title, platform)
    for result in results:  # eerst de hoofdnaam, dan pas alternatieve namen
        if tight(result["name"]) in wanted:
            return result["image"]
    for result in results:
        if wanted & {tight(n) for n in result["names"]}:
            return result["image"]
    return None


def download(image_id):
    if not re.fullmatch(r"[a-z0-9]{2,40}", image_id or ""):
        raise IgdbError("Ongeldige afbeelding.")
    try:
        image = _http(IMAGE_URL.format(image_id))
    except (urllib.error.URLError, TimeoutError):
        raise IgdbError("De afbeelding kon niet worden opgehaald.") from None
    if not image.startswith(b"\xff\xd8\xff") or len(image) > 1_500_000:
        raise IgdbError("Onverwacht afbeeldingsbestand.")
    return image
