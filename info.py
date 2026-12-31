"""Extra informatie per game: IGDB (speeltijd, uitgever, ...) en optioneel Metacritic via RAWG."""
import json
import os
import re
import time
import urllib.error
import urllib.parse

from flask import abort, jsonify, request

import db
import igdb

RAWG_URL = "https://api.rawg.io/api/games?"
FRESH = 30 * 86400   # gevonden gegevens na een maand verversen
RETRY = 7 * 86400    # niets gevonden: na een week opnieuw proberen
PEGI = {"Three": "3", "Seven": "7", "Twelve": "12", "Sixteen": "16", "Eighteen": "18"}
# Onderdelen die een gebruiker aan of uit kan zetten.
PARTS = [("time", "Uitspeeltijd"), ("score", "Score"), ("publisher", "Uitgever"),
         ("developer", "Ontwikkelaar"), ("released", "Releasedatum"), ("genres", "Genres"),
         ("modes", "Spelmodi"), ("age", "Leeftijd (PEGI)"), ("summary", "Omschrijving"),
         ("trailer", "Link naar trailer"), ("hltb", "Link naar HowLongToBeat"),
         ("screenshots", "Screenshots"), ("similar", "Vergelijkbare games")]
DEFAULT_PARTS = [key for key, _ in PARTS if key not in ("screenshots", "similar")]


def _term(title):
    return re.sub(r'["\\;]', " ", title or "").strip()


def candidates(title, platform=None):
    term = _term(title)
    if not term:
        return []
    platform_id = igdb.PLATFORMS.get(igdb.tight(platform))
    where = f" where platforms = ({platform_id});" if platform_id else ""
    rows = igdb._ask(f'search "{term}"; fields name,alternative_names.name,first_release_date;'
                     f'{where} limit 12;')
    result = []
    for row in rows:
        released = row.get("first_release_date")
        result.append({"id": row["id"], "name": row.get("name", ""),
                       "names": [row.get("name", "")]
                       + [a.get("name", "") for a in row.get("alternative_names", [])],
                       "year": time.gmtime(released).tm_year if released and released > 0 else None})
    return result


def match(title, platform):
    """Alleen automatisch koppelen bij exact dezelfde titel."""
    wanted = {igdb.tight(title), igdb.tight(re.sub(r"\(.*?\)|\[.*?\]", "", title))} - {""}
    results = candidates(title, platform)
    for result in results:  # eerst de hoofdnaam, dan alternatieve namen
        if igdb.tight(result["name"]) in wanted:
            return result["id"]
    for result in results:
        if wanted & {igdb.tight(n) for n in result["names"]}:
            return result["id"]
    return None


def _optional(query, endpoint="games"):
    """Een onderdeel dat mislukt mag de rest van de informatie niet tegenhouden."""
    try:
        return igdb._ask(query, endpoint)
    except igdb.IgdbError:
        return []


def details(igdb_id):
    igdb_id = int(igdb_id)
    rows = igdb._ask(
        "fields name,summary,first_release_date,genres.name,game_modes.name,"
        "involved_companies.company.name,involved_companies.publisher,involved_companies.developer,"
        "aggregated_rating,aggregated_rating_count,screenshots.image_id,videos.video_id,"
        f"similar_games.name; where id = {igdb_id};")
    if not rows:
        return None
    row = rows[0]

    def names(key):
        return [x["name"] for x in row.get(key, []) if isinstance(x, dict) and x.get("name")]

    def companies(role):
        return [c["company"]["name"] for c in row.get("involved_companies", [])
                if c.get(role) and isinstance(c.get("company"), dict)]

    released = row.get("first_release_date")
    data = {
        "igdb_id": igdb_id, "name": row.get("name"), "summary": row.get("summary"),
        "released": time.strftime("%Y-%m-%d", time.gmtime(released)) if released and released > 0 else None,
        "genres": names("genres"), "modes": names("game_modes"),
        "publisher": companies("publisher"), "developer": companies("developer"),
        "critics": round(row["aggregated_rating"]) if row.get("aggregated_rating") else None,
        "critics_count": row.get("aggregated_rating_count"),
        "screenshots": [s["image_id"] for s in row.get("screenshots", [])
                        if re.fullmatch(r"[a-z0-9]{2,40}", str(s.get("image_id", "")))][:4],
        "video": next((v["video_id"] for v in row.get("videos", [])
                       if re.fullmatch(r"[\w-]{6,20}", str(v.get("video_id", "")))), None),
        "similar": names("similar_games")[:6], "time": None, "age": None}
    for beat in _optional(f"fields hastily,normally,completely; where game_id = {igdb_id};",
                          "game_time_to_beats"):
        data["time"] = {k: beat.get(k) for k in ("hastily", "normally", "completely")}
    for game in _optional("fields age_ratings.organization.name,age_ratings.rating_category.rating; "
                          f"where id = {igdb_id};"):
        for rating in game.get("age_ratings", []):
            if (rating.get("organization") or {}).get("name") == "PEGI":
                value = str((rating.get("rating_category") or {}).get("rating") or "")
                data["age"] = PEGI.get(value, value) or None
    return data


def metacritic(title):
    """Metacritic-score via RAWG; alleen bij exact dezelfde titel. None als het niet lukt."""
    key = os.environ.get("RAWG_API_KEY", "").strip()
    if not key or not title:
        return None
    query = urllib.parse.urlencode({"key": key, "search": title, "search_precise": "true",
                                    "page_size": 10})
    try:
        results = json.loads(igdb._http(RAWG_URL + query, None,
                                        {"User-Agent": "Bananabox"})).get("results", [])
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None
    for row in results:
        if igdb.tight(row.get("name")) == igdb.tight(title) and row.get("metacritic"):
            return {"score": row["metacritic"], "slug": row.get("slug")}
    return None


def key_for(game):
    return f"{igdb.tight(game['title'])}|{igdb.tight(game['platform'])}"


def brief(raw, game):
    """Score en normale speeltijd in uren, voor sorteren en filteren."""
    data = json.loads(raw) if raw else {}
    if data.get("for") != key_for(game):
        data = {}
    critic = data.get("metacritic") or {}
    beat = data.get("time") or {}
    seconds = beat.get("normally") or beat.get("hastily") or beat.get("completely")
    released = data.get("released")
    return {"genres": data.get("genres") or [], "year": int(released[:4]) if released else None,
            "score": critic.get("score") or data.get("critics"),
            "hours": round(seconds / 3600, 1) if seconds else None}


def fresh(data, fetched):
    # Een game die nog moet verschijnen vaker verversen: de datum kan verschuiven.
    released = data.get("released")
    coming = not released or released > time.strftime("%Y-%m-%d")
    return time.time() - fetched <= (FRESH if data["found"] and not coming else RETRY)


def store(game_id, data, fetched=None):
    with db.connect() as con:
        # De game kan intussen verwijderd zijn.
        if con.execute("SELECT 1 FROM games WHERE id=%s FOR UPDATE", (game_id,)).fetchone():
            con.execute("INSERT INTO game_info VALUES (%s,%s,%s) ON CONFLICT (game_id) "
                        "DO UPDATE SET data=EXCLUDED.data, fetched=EXCLUDED.fetched",
                        (game_id, json.dumps(data), int(fetched or time.time())))


def collect(game, igdb_id, chosen):
    data = details(igdb_id) if igdb_id else None
    data = data or {}
    data["metacritic"] = metacritic(data.get("name") or game["title"])
    data.update({"for": key_for(game), "found": bool(data.get("igdb_id")), "chosen": chosen})
    return data


def refresh(game, cached):
    """Haalt opnieuw op; een eerder zelf gekozen game blijft gekozen."""
    chosen = bool(cached and cached.get("chosen"))
    igdb_id = cached["igdb_id"] if chosen else match(game["title"], game["platform"])
    return collect(game, igdb_id, chosen)


def register(app, login_required, game_access):
    def load(game_id, need="read"):
        with db.connect() as con:
            game = game_access(con, game_id, need)
            row = con.execute("SELECT data, fetched FROM game_info WHERE game_id=%s",
                              (game_id,)).fetchone()
        cached = json.loads(row["data"]) if row else None
        if cached and cached.get("for") != key_for(game):
            cached = None  # titel of platform is aangepast
        return game, cached, int(row["fetched"]) if row else 0

    @app.get("/api/games/<int:game_id>/info")
    @login_required
    def game_info(game_id):
        game, cached, fetched = load(game_id)
        if not igdb.configured():
            return jsonify(configured=False)
        if not cached or not fresh(cached, fetched):
            try:
                cached = refresh(game, cached)
                store(game_id, cached)
            except igdb.IgdbError as error:
                if not cached:  # oude gegevens zijn beter dan een foutmelding
                    abort(400, str(error))
        return jsonify(configured=True, info=cached, **brief(json.dumps(cached), game))

    @app.get("/api/games/<int:game_id>/info/search")
    @login_required
    def info_search(game_id):
        game, *_ = load(game_id, "edit")
        if not igdb.configured():
            abort(400, "Stel eerst de IGDB-sleutel in bij de container.")
        term = request.args.get("q", "").strip()[:200] or game["title"]
        try:
            results = candidates(term, game["platform"]) or candidates(term)
        except igdb.IgdbError as error:
            abort(400, str(error))
        return jsonify([{k: r[k] for k in ("id", "name", "year")} for r in results])

    @app.post("/api/games/<int:game_id>/info")
    @login_required
    def info_choose(game_id):
        game, *_ = load(game_id, "edit")
        igdb_id = (request.get_json(silent=True) or {}).get("id")
        if not igdb.configured() or not isinstance(igdb_id, int) or igdb_id < 1:
            abort(400, "Ongeldige keuze.")
        try:
            data = collect(game, igdb_id, True)
        except igdb.IgdbError as error:
            abort(400, str(error))
        store(game_id, data)
        return jsonify(configured=True, info=data, **brief(json.dumps(data), game))
