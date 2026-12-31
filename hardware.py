"""Consoles, controllers en accessoires, per gebruiker."""
import time

from flask import Response, abort, g, jsonify, request

import commons
import db
import excel

KINDS = ["Console", "Controller", "Accessoire", "Kabel of voeding", "Overig"]
STATUSES = ["Werkt", "Deels defect", "Defect", "Niet getest"]
COLUMNS = ["kind", "platform", "name", "color", "quantity", "status", "notes", "parent_id",
           "price", "value", "loaned_to", "date_loaned", "barcode"]


def register(app, login_required):
    import lists  # hier, omdat lists zelf hardware.KINDS importeert

    def find(con, item_id, need="edit"):
        row = con.execute("SELECT * FROM hardware WHERE id=%s", (item_id,)).fetchone()
        role = row and ("own" if row["owner_id"] == g.user["id"]
                        else lists.share_role(con, row["list_id"]))
        lists.require(role, need)
        row["role"] = role
        return row

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        return data

    def payload(con, data, list_id, item_id=None):
        item = {f: excel.clean_text(f, data.get(f))
                for f in ("platform", "name", "color", "notes", "barcode")}
        item["kind"], item["status"] = data.get("kind"), data.get("status")
        if item["kind"] not in KINDS or item["status"] not in STATUSES or not item["name"]:
            abort(400, "Soort, naam en status zijn verplicht.")
        item["quantity"] = excel.clean_players(data.get("quantity"))
        if not item["quantity"]:
            abort(400, "Vul een aantal van 1 tot 999 in.")
        item["parent_id"] = None
        if data.get("parent_id") and item["kind"] != "Console":
            try:
                parent_id = int(data["parent_id"])
            except (TypeError, ValueError):
                abort(400, "Ongeldige koppeling.")
            parent = con.execute("SELECT * FROM hardware WHERE id=%s AND list_id=%s",
                                 (parent_id, list_id)).fetchone()
            if not parent or parent["kind"] != "Console" or parent["id"] == item_id:
                abort(400, "Koppelen kan alleen aan een console in dezelfde lijst.")
            item["parent_id"] = parent["id"]
        item["list_id"] = list_id
        for field in excel.MONEY_FIELDS:
            item[field] = excel.clean_money(data.get(field))
        item["loaned_to"] = excel.clean_text("loaned_to", data.get("loaned_to"))
        item["date_loaned"] = excel.loan_date(item["loaned_to"], data.get("date_loaned"))
        return item

    @app.get("/api/hardware")
    @login_required
    def hardware_list():
        chosen = request.args.get("list", "all")
        with db.connect() as con:
            if chosen == "all":
                where, value, role = "hardware.owner_id=%s", g.user["id"], "own"
            else:
                info = lists.target(con, chosen, "hardware", "read")
                where, value, role = "hardware.list_id=%s", info["id"], info["role"]
            rows = con.execute(
                "SELECT hardware.*, i.version AS photo, i.credit FROM hardware "
                "LEFT JOIN hardware_images i ON i.hardware_id = hardware.id "
                f"WHERE {where} ORDER BY lower(name), hardware.id", (value,)).fetchall()
        for row in rows:
            row.pop("owner_id")
            row["own"], row["can_edit"] = role == "own", role != "read"
            row["date_loaned"] = row["date_loaned"].isoformat() if row["date_loaned"] else None
            for field in excel.MONEY_FIELDS:
                row[field] = None if row[field] is None else float(row[field])
            if role == "read":
                row.update(dict.fromkeys(("notes", "price", "value", "loaned_to", "date_loaned")))
        return jsonify(rows)

    @app.post("/api/hardware")
    @login_required
    def hardware_add():
        data = body()
        with db.connect() as con:
            to = lists.target(con, data.get("list_id"), "hardware")
            item = payload(con, data, to["id"])
            cols = COLUMNS + ["list_id", "owner_id"]
            row = con.execute(
                f"INSERT INTO hardware ({','.join(cols)}) "
                f"VALUES ({','.join(['%s'] * len(cols))}) RETURNING id",
                [item[c] for c in COLUMNS] + [to["id"], to["owner_id"]]).fetchone()
        return jsonify(row), 201

    @app.put("/api/hardware/<int:item_id>")
    @login_required
    def hardware_update(item_id):
        data = body()
        with db.connect() as con:
            current = find(con, item_id)
            list_id = current["list_id"]
            if data.get("list_id") not in (None, "") and str(data["list_id"]) != str(list_id):
                lists.require(current["role"], "own")
                list_id = lists.target(con, data["list_id"], "hardware", "own")["id"]
            item = payload(con, data, list_id, item_id)
            cols = COLUMNS + ["list_id"]
            con.execute(f"UPDATE hardware SET {','.join(c + '=%s' for c in cols)} WHERE id=%s",
                        [item[c] for c in cols] + [item_id])
            if item["kind"] != "Console":  # niets meer aan een niet-console koppelen
                con.execute("UPDATE hardware SET parent_id=NULL WHERE parent_id=%s", (item_id,))
            else:  # gekoppelde onderdelen verhuizen mee met de console
                con.execute("UPDATE hardware SET list_id=%s WHERE parent_id=%s", (list_id, item_id))
        return jsonify(id=item_id)

    @app.delete("/api/hardware/<int:item_id>")
    @login_required
    def hardware_delete(item_id):
        with db.connect() as con:
            find(con, item_id)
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
            find(con, item_id, "read")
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
            find(con, item_id)
            save_image(con, item_id, image)
        return jsonify(ok=True)

    @app.delete("/api/hardware/<int:item_id>/cover")
    @login_required
    def hardware_image_delete(item_id):
        with db.connect() as con:
            find(con, item_id)
            con.execute("DELETE FROM hardware_images WHERE hardware_id=%s", (item_id,))
        return jsonify(ok=True)

    @app.get("/api/hardware/<int:item_id>/photos")
    @login_required
    def hardware_photos(item_id):
        with db.connect() as con:
            item = find(con, item_id)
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
            find(con, item_id)
        try:
            image, credit = commons.fetch(title)
        except commons.CommonsError as error:
            abort(400, str(error))
        with db.connect() as con:
            find(con, item_id)
            save_image(con, item_id, image, credit)
        return jsonify(credit=credit)
