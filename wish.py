"""Cover, foto en game-informatie bij een wens op de wishlist."""
import json
import time

from flask import Response, abort, jsonify, request

import commons
import db
import igdb
import info
import lists

MAX_IMAGE = 1_500_000


def save_image(con, item_id, image, credit=None):
    con.execute(
        "INSERT INTO item_images VALUES (%s,%s,%s,%s) ON CONFLICT (item_id) "
        "DO UPDATE SET image=EXCLUDED.image, version=EXCLUDED.version, credit=EXCLUDED.credit",
        (item_id, image, int(time.time() * 1000), credit))


def register(app, login_required):
    base = "/api/lists/<int:list_id>/items/<int:item_id>"

    def find(con, list_id, item_id, need="edit"):
        lists.access(con, list_id, need, "wishlist")
        row = con.execute("SELECT * FROM list_items WHERE id=%s AND list_id=%s",
                          (item_id, list_id)).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    def lookup(list_id, item_id, need="edit"):
        with db.connect() as con:
            return find(con, list_id, item_id, need)

    def store_image(list_id, item_id, image, credit=None):
        # Opnieuw controleren: ophalen duurde even.
        with db.connect() as con:
            find(con, list_id, item_id)
            save_image(con, item_id, image, credit)

    @app.get(base + "/cover")
    @login_required
    def wish_image(list_id, item_id):
        with db.connect() as con:
            find(con, list_id, item_id, "read")
            row = con.execute("SELECT image FROM item_images WHERE item_id=%s",
                              (item_id,)).fetchone()
        if not row:
            abort(404, "Geen foto.")
        image = bytes(row["image"])
        response = Response(image, mimetype=commons.image_type(image))
        response.headers["Cache-Control"] = "private, max-age=31536000"
        return response

    @app.put(base + "/cover")
    @login_required
    def wish_upload(list_id, item_id):
        image = request.get_data()
        if commons.image_type(image) != "image/jpeg" or len(image) > MAX_IMAGE:
            abort(400, "Alleen een JPEG tot 1,5 MB.")
        store_image(list_id, item_id, image)
        return jsonify(ok=True)

    @app.delete(base + "/cover")
    @login_required
    def wish_image_delete(list_id, item_id):
        with db.connect() as con:
            find(con, list_id, item_id)
            con.execute("DELETE FROM item_images WHERE item_id=%s", (item_id,))
        return jsonify(ok=True)

    # Games zoeken hun cover bij IGDB, hardware een foto op Wikimedia Commons.
    @app.get(base + "/cover/search")
    @login_required
    def wish_search(list_id, item_id):
        item = lookup(list_id, item_id)
        term = request.args.get("q", "").strip()[:200]
        try:
            if item["kind"] == "Game":
                if not igdb.configured():
                    abort(400, "Stel eerst IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container.")
                term = term or item["title"]
                found = igdb.search(term, item["platform"]) or igdb.search(term)
                results = [{"ref": r["image"],
                            "thumb": "https://images.igdb.com/igdb/image/upload/t_cover_small/"
                                     + r["image"] + ".jpg",
                            "label": r["name"] + (f" ({r['year']})" if r["year"] else "")}
                           for r in found]
            else:
                term = term or commons.suggestion(item["title"], item["platform"], None, item["kind"])
                found = commons.search(term, commons.alternatives(
                    item["title"], item["platform"], item["kind"]))
                results = [{"ref": r["title"], "thumb": r["thumb"], "label": r["credit"]}
                           for r in found]
        except (igdb.IgdbError, commons.CommonsError) as error:
            abort(400, str(error))
        return jsonify(term=term, results=results)

    @app.post(base + "/cover/choose")
    @login_required
    def wish_choose(list_id, item_id):
        item = lookup(list_id, item_id)
        ref = str((request.get_json(silent=True) or {}).get("ref") or "")
        credit = None
        try:
            if item["kind"] == "Game":
                image = igdb.download(ref)
            else:
                if not ref.startswith("File:") or "|" in ref or len(ref) > 300:
                    abort(400, "Ongeldige foto.")
                image, credit = commons.fetch(ref)
        except (igdb.IgdbError, commons.CommonsError) as error:
            abort(400, str(error))
        store_image(list_id, item_id, image, credit)
        return jsonify(ok=True)

    @app.post(base + "/cover/auto")
    @login_required
    def wish_auto(list_id, item_id):
        """Vanzelf een cover, alleen bij een bekend platform en precies dezelfde titel."""
        item = lookup(list_id, item_id)
        with db.connect() as con:
            have = con.execute("SELECT 1 FROM item_images WHERE item_id=%s", (item_id,)).fetchone()
        if have or item["kind"] != "Game" or not igdb.configured():
            return jsonify(found=False)
        try:
            image_id = igdb.best_match(item["title"], item["platform"])
            image = igdb.download(image_id) if image_id else None
        except igdb.IgdbError:
            return jsonify(found=False)
        if image:
            store_image(list_id, item_id, image)
        return jsonify(found=bool(image))

    @app.get(base + "/info")
    @login_required
    def wish_info(list_id, item_id):
        item = lookup(list_id, item_id, "read")
        if item["kind"] != "Game" or not igdb.configured():
            return jsonify(configured=False)
        game = {"title": item["title"], "platform": item["platform"] or ""}
        with db.connect() as con:
            row = con.execute("SELECT data, fetched FROM item_info WHERE item_id=%s",
                              (item_id,)).fetchone()
        cached = json.loads(row["data"]) if row else None
        if cached and cached.get("for") != info.key_for(game):
            cached = None  # titel of platform is aangepast
        if not cached or not info.fresh(cached, int(row["fetched"])):
            try:
                cached = info.refresh(game, cached)
                with db.connect() as con:
                    if con.execute("SELECT 1 FROM list_items WHERE id=%s FOR UPDATE",
                                   (item_id,)).fetchone():
                        con.execute("INSERT INTO item_info VALUES (%s,%s,%s) ON CONFLICT (item_id) "
                                    "DO UPDATE SET data=EXCLUDED.data, fetched=EXCLUDED.fetched",
                                    (item_id, json.dumps(cached), int(time.time())))
            except igdb.IgdbError as error:
                if not cached:
                    abort(400, str(error))
        return jsonify(configured=True, info=cached)
