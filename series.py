"""Series compleet maken: welke delen heb je al, volgens IGDB."""
import re

from flask import abort, g, jsonify, request

import db
import igdb


def register(app, login_required):
    def require_igdb():
        if not igdb.configured():
            abort(400, "Hiervoor zijn IGDB_CLIENT_ID en IGDB_CLIENT_SECRET nodig bij de container.")

    @app.get("/api/series")
    @login_required
    def search_series():
        require_igdb()
        try:
            return jsonify(igdb.find_series(request.args.get("q", "")[:100]))
        except igdb.IgdbError as error:
            abort(400, str(error))

    @app.get("/api/series/<int:series_id>")
    @login_required
    def series_overview(series_id):
        require_igdb()
        try:
            found = igdb.series_games(series_id)
        except igdb.IgdbError as error:
            abort(400, str(error))
        with db.connect() as con:
            owned = con.execute("SELECT title, platform FROM games WHERE owner_id=%s",
                                (g.user["id"],)).fetchall()
            wished = con.execute(
                "SELECT i.title FROM list_items i JOIN lists l ON l.id=i.list_id "
                "WHERE l.owner_id=%s AND l.kind='wishlist'", (g.user["id"],)).fetchall()
        platforms = {}
        for game in owned:
            # Ook zonder toevoeging tussen haakjes, zoals "(Remastered)".
            for title in (game["title"], re.sub(r"\(.*?\)|\[.*?\]", "", game["title"])):
                platforms.setdefault(igdb.tight(title), set()).add(game["platform"])
        wishes = {igdb.tight(w["title"]) for w in wished}
        result = []
        for game in found:
            names = {igdb.tight(n) for n in game.pop("names")} - {""}
            have = set().union(*(platforms.get(n, set()) for n in names))
            result.append({**game, "owned": sorted(have), "wished": bool(names & wishes)})
        return jsonify(result)
