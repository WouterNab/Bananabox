"""Consoles, controllers en accessoires, per gebruiker."""
import time

from flask import Response, abort, g, jsonify, request

import commons
import db
import excel

KINDS = ["Console", "Controller", "Accessoire", "Kabel of voeding", "Overig"]
STATUSES = ["Werkt", "Deels defect", "Defect", "Niet getest"]
COLUMNS = ["kind", "platform", "name", "color", "quantity", "status", "notes", "parent_id"]


def register(app, login_required):
    def own(con, item_id):
        row = con.execute("SELECT * FROM hardware WHERE id=%s AND owner_id=%s",
                          (item_id, g.user["id"])).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    def payload(con, item_id=None):
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        item = {f: excel.clean_text(f, data.get(f))
                for f in ("platform", "name", "color", "notes")}
        item["kind"], item["status"] = data.get("kind"), data.get("status")
        if item["kind"] not in KINDS or item["status"] not in STATUSES or not item["name"]:
            abort(400, "Soort, naam en status zijn verplicht.")
        item["quantity"] = excel.clean_players(data.get("quantity"))
        if not item["quantity"]:
            abort(400, "Vul een aantal van 1 tot 999 in.")
        item["parent_id"] = None
        if data.get("parent_id") and item["kind"] != "Console":
            try:
                parent = own(con, int(data["parent_id"]))
            except (TypeError, ValueError):
                abort(400, "Ongeldige koppeling.")
            if parent["kind"] != "Console" or parent["id"] == item_id:
                abort(400, "Koppelen kan alleen aan een console.")
            item["parent_id"] = parent["id"]
        return item

    @app.get("/api/hardware")
    @login_required
    def hardware_list():
        with db.connect() as con:
            rows = con.execute(
                "SELECT hardware.*, i.version AS photo, i.credit FROM hardware "
                "LEFT JOIN hardware_images i ON i.hardware_id = hardware.id "
                "WHERE owner_id=%s ORDER BY lower(name), hardware.id", (g.user["id"],)).fetchall()
        for row in rows:
            row.pop("owner_id")
        return jsonify(rows)

    @app.post("/api/hardware")
    @login_required
    def hardware_add():
        with db.connect() as con:
            item = payload(con)
            row = con.execute(
                f"INSERT INTO hardware ({','.join(COLUMNS)},owner_id) "
                f"VALUES ({','.join(['%s'] * (len(COLUMNS) + 1))}) RETURNING id",
                [item[c] for c in COLUMNS] + [g.user["id"]]).fetchone()
        return jsonify(row), 201

    @app.put("/api/hardware/<int:item_id>")
    @login_required
    def hardware_update(item_id):
        with db.connect() as con:
            own(con, item_id)
            item = payload(con, item_id)
            con.execute(f"UPDATE hardware SET {','.join(c + '=%s' for c in COLUMNS)} WHERE id=%s",
                        [item[c] for c in COLUMNS] + [item_id])
            if item["kind"] != "Console":  # niets meer aan een niet-console koppelen
                con.execute("UPDATE hardware SET parent_id=NULL WHERE parent_id=%s", (item_id,))
        return jsonify(id=item_id)

    @app.delete("/api/hardware/<int:item_id>")
    @login_required
    def hardware_delete(item_id):
        with db.connect() as con:
            own(con, item_id)
            con.execute("DELETE FROM hardware WHERE id=%s", (item_id,))
        return jsonify(ok=True)

    # ---------- foto's ----------
    def save_image(con, item_id, image, credit=None):
        con.execute(
            "INSERT INTO hardware_images VALUES (%s,%s,%s,%s) ON CONFLICT (hardware_id) "
            "DO UPDATE SET image=EXCLUDED.image, version=EXCLUDED.version, credit=EXCLUDED.credit",
            (item_id, image, int(time.time() * 1000), credit))

    @app.get("/api/hardware/<int:item_id>/cover")
    @login_required
    def hardware_image(item_id):
        with db.connect() as con:
            own(con, item_id)
            row = con.execute("SELECT image FROM hardware_images WHERE hardware_id=%s",
                              (item_id,)).fetchone()
        if not row:
            abort(404, "Geen foto.")
        image = bytes(row["image"])
        response = Response(image, mimetype=commons.image_type(image))
        response.headers["Cache-Control"] = "private, max-age=31536000"
        return response

    @app.put("/api/hardware/<int:item_id>/cover")
    @login_required
    def hardware_upload(item_id):
        image = request.get_data()
        if commons.image_type(image) != "image/jpeg" or len(image) > 1_500_000:
            abort(400, "Alleen een JPEG tot 1,5 MB.")
        with db.connect() as con:
            own(con, item_id)
            save_image(con, item_id, image)
        return jsonify(ok=True)

    @app.delete("/api/hardware/<int:item_id>/cover")
    @login_required
    def hardware_image_delete(item_id):
        with db.connect() as con:
            own(con, item_id)
            con.execute("DELETE FROM hardware_images WHERE hardware_id=%s", (item_id,))
        return jsonify(ok=True)

    @app.get("/api/hardware/<int:item_id>/photos")
    @login_required
    def hardware_photos(item_id):
        with db.connect() as con:
            item = own(con, item_id)
        term = request.args.get("q", "").strip()[:200] or commons.suggestion(
            item["name"], item["platform"], item["color"], item["kind"])
        try:
            results = commons.search(
                term, commons.alternatives(item["name"], item["platform"], item["kind"]),
                item["color"])
        except commons.CommonsError as error:
            abort(400, str(error))
        return jsonify(term=term, results=results)

    @app.post("/api/hardware/<int:item_id>/photos")
    @login_required
    def hardware_photo_choose(item_id):
        title = str((request.get_json(silent=True) or {}).get("title") or "")
        if not title.startswith("File:") or "|" in title or len(title) > 300:
            abort(400, "Ongeldige foto.")
        with db.connect() as con:
            own(con, item_id)
        try:
            image, credit = commons.fetch(title)
        except commons.CommonsError as error:
            abort(400, str(error))
        with db.connect() as con:
            own(con, item_id)
            save_image(con, item_id, image, credit)
        return jsonify(credit=credit)
