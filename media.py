"""Foto's herkennen, cover art en game-informatie ophalen."""
from flask import abort, g, jsonify, request

import barcode
import coverjob
import covermatch
import db
import frontcover
import igdb
import infojob
import scandex
from games import game_access
from web import login_required
from i18n import t

def register(app):
    # ---------- game-informatie ----------
    @app.get("/api/info/status")
    @login_required
    def info_status():
        return jsonify(infojob.status(g.user["id"]))

    @app.post("/api/info/fetch")
    @login_required
    def info_fetch():
        require_igdb()
        infojob.start(g.user["id"])
        return jsonify(infojob.status(g.user["id"]))

    @app.post("/api/info/stop")
    @login_required
    def info_stop():
        infojob.stop(g.user["id"])
        return jsonify(ok=True)

    # ---------- streepjescode uit een foto ----------
    @app.post("/api/barcode")
    @login_required
    def barcode_read():
        return jsonify(code=barcode.read(request.get_data()))

    # ---------- onbekende code opzoeken bij ScanDex en UPCitemdb ----------
    @app.get("/api/barcode/lookup")
    @login_required
    def barcode_lookup():
        code = request.args.get("code", "")
        if not (code.isascii() and code.isdigit() and 8 <= len(code) <= 14):
            abort(400, "Dit is geen volledige streepjescode.")
        if not scandex.token():
            return jsonify(name=None)
        try:
            return jsonify(scandex.lookup(code) or {"name": None})
        except scandex.Refused:
            return jsonify(name=None, error=t("ScanDex weigert de sleutel. Controleer SCANDEX_TOKEN."))

    def codes_for(title, platform):
        try:
            return jsonify(results=scandex.search(title, platform))
        except scandex.Full:
            return jsonify(results=[], error=t("De gratis daglimiet van UPCitemdb is op. Probeer het morgen."))
        except scandex.Refused:
            return jsonify(results=[])

    @app.get("/api/games/<int:game_id>/barcode/search")
    @login_required
    def barcode_search(game_id):
        with db.connect() as con:
            game_access(con, game_id)
            game = con.execute("SELECT title, platform FROM games WHERE id=%s",
                               (game_id,)).fetchone()
        return codes_for(game["title"], game["platform"])

    # Voor iets dat nog geen game is, zoals een wens: zoeken op wat er in het venster staat.
    @app.get("/api/barcode/search")
    @login_required
    def barcode_search_name():
        title = request.args.get("title", "").strip()[:200]
        if not title:
            abort(400, "Vul eerst een naam in.")
        return codes_for(title, request.args.get("platform", "")[:100])

    # ---------- game herkennen aan een foto van de voorkant ----------
    @app.post("/api/frontcover")
    @login_required
    def frontcover_read():
        photo = request.get_data()
        words = frontcover.read_words(photo)  # controleert ook of het een bruikbare foto is
        with db.connect() as con:
            games = con.execute("SELECT id, title, platform FROM games WHERE owner_id=%s",
                                (g.user["id"],)).fetchall()
            seen = covermatch.rank(con, g.user["id"], photo)
        by_text = [game["id"] for game in frontcover.rank(words, games)]
        # Eerst wat op beeld én tekst klopt, dan een zeker beeld, dan tekst, dan twijfelgevallen.
        both = [i for i, _ in seen if i in by_text]
        sure = [i for i, certain in seen if certain]
        doubt = [i for i, _ in seen]
        return jsonify(ids=list(dict.fromkeys(both + sure + by_text + doubt))[:8])

    # ---------- cover art via IGDB ----------
    def require_igdb():
        if not igdb.configured():
            abort(400, "Stel eerst IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container.")

    @app.get("/api/covers/status")
    @login_required
    def cover_status():
        return jsonify(coverjob.status(g.user["id"]))

    @app.post("/api/covers/fetch")
    @login_required
    def cover_fetch():
        require_igdb()
        coverjob.start(g.user["id"])
        return jsonify(coverjob.status(g.user["id"]))

    @app.post("/api/covers/stop")
    @login_required
    def cover_stop():
        coverjob.stop(g.user["id"])
        return jsonify(ok=True)

    @app.get("/api/games/<int:game_id>/cover/search")
    @login_required
    def cover_search(game_id):
        require_igdb()
        with db.connect() as con:
            game_access(con, game_id)
            game = con.execute("SELECT title, platform FROM games WHERE id=%s",
                               (game_id,)).fetchone()
        term = request.args.get("q", "").strip()[:200] or game["title"]
        try:
            # Zonder resultaat op dit platform: zoek op alle platforms.
            results = igdb.search(term, game["platform"]) or igdb.search(term)
        except igdb.IgdbError as error:
            abort(400, str(error))
        return jsonify([{k: r[k] for k in ("name", "year", "image")} for r in results])

    @app.post("/api/games/<int:game_id>/cover/igdb")
    @login_required
    def cover_choose(game_id):
        require_igdb()
        data = request.get_json(silent=True) or {}
        with db.connect() as con:
            game_access(con, game_id)
        try:
            image = igdb.download(str(data.get("image") or ""))
        except igdb.IgdbError as error:
            abort(400, str(error))
        with db.connect() as con:
            game_access(con, game_id)
            coverjob.save(con, game_id, image, overwrite=True)
        return jsonify(ok=True)
