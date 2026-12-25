"""Wishlist en eigen lijsten, te delen met andere gebruikers (lezen of bewerken)."""
import datetime as dt

from flask import Response, abort, g, jsonify, request

import db
import excel
import hardware

ITEM_KINDS = ["Game"] + hardware.KINDS


def relink_snapshot(con, owner_id):
    """Onthoudt welke games op lijsten staan, voordat de collectie wordt gewist."""
    return con.execute(
        "SELECT i.list_id, i.notes, i.added_by, x.platform, x.title, x.edition "
        "FROM list_items i JOIN games x ON x.id = i.game_id WHERE x.owner_id=%s", (owner_id,)).fetchall()


def relink(con, owner_id, snapshot):
    """Koppelt na opnieuw importeren dezelfde games weer aan hun lijsten.

    Staat een game niet meer in het bestand, dan blijft hij als los item op de lijst.
    """
    def key(game):
        return tuple((game[f] or "").strip().lower() for f in ("platform", "title", "edition"))

    free = {}
    for game in con.execute("SELECT id, platform, title, edition FROM games WHERE owner_id=%s "
                            "ORDER BY id", (owner_id,)).fetchall():
        free.setdefault(key(game), []).append(game["id"])
    used = {}
    for item in snapshot:
        candidates = free.get(key(item), [])
        index = used.get((item["list_id"], key(item)), 0)
        used[(item["list_id"], key(item))] = index + 1
        game_id = candidates[index] if index < len(candidates) else None
        con.execute(
            "INSERT INTO list_items (list_id, game_id, kind, title, platform, notes, added_by) "
            "VALUES (%s,%s,'Game',%s,%s,%s,%s)",
            (item["list_id"], game_id, None if game_id else item["title"],
             None if game_id else item["platform"], item["notes"], item["added_by"]))


def register(app, login_required, insert_game):
    def access(con, list_id, need="read"):
        """need: read, edit of own. Zonder toegang doen we alsof de lijst niet bestaat."""
        row = con.execute("SELECT l.*, u.username AS owner FROM lists l "
                          "JOIN users u ON u.id = l.owner_id WHERE l.id=%s", (list_id,)).fetchone()
        role = None
        if row and row["owner_id"] == g.user["id"]:
            role = "own"
        elif row:
            share = con.execute("SELECT can_edit FROM list_shares WHERE list_id=%s AND user_id=%s",
                                (list_id, g.user["id"])).fetchone()
            if share:
                role = "edit" if share["can_edit"] else "read"
        if not role:
            abort(404, "Lijst niet gevonden.")
        if ["read", "edit", "own"].index(role) < ["read", "edit", "own"].index(need):
            abort(403, "Je mag deze lijst niet wijzigen.")
        row["role"] = role
        return row

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        return data

    def get_item(con, list_id, item_id):
        row = con.execute("SELECT * FROM list_items WHERE id=%s AND list_id=%s",
                          (item_id, list_id)).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    def free_item(data):
        item = {f: excel.clean_text(f, data.get(f)) for f in ("title", "platform")}
        item["notes"] = excel.clean_text("remarks", data.get("notes"))
        item["kind"] = data.get("kind") or "Game"
        if not item["title"] or item["kind"] not in ITEM_KINDS:
            abort(400, "Vul een naam in.")
        return item

    # ---------- lijsten ----------
    @app.get("/api/lists")
    @login_required
    def all_lists():
        with db.connect() as con:
            con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,'Wishlist','wishlist') "
                        "ON CONFLICT DO NOTHING", (g.user["id"],))
            rows = con.execute(
                "SELECT l.id, l.name, l.kind, u.username AS owner, "
                "CASE WHEN l.owner_id=%s THEN 'own' WHEN s.can_edit THEN 'edit' ELSE 'read' END AS role, "
                "(SELECT count(*) FROM list_items i WHERE i.list_id=l.id) AS items "
                "FROM lists l JOIN users u ON u.id=l.owner_id "
                "LEFT JOIN list_shares s ON s.list_id=l.id AND s.user_id=%s "
                "WHERE l.owner_id=%s OR s.user_id IS NOT NULL "
                "ORDER BY (l.kind<>'wishlist'), lower(l.name), l.id",
                (g.user["id"], g.user["id"], g.user["id"])).fetchall()
            shares = con.execute(
                "SELECT s.list_id, s.user_id, s.can_edit FROM list_shares s "
                "JOIN lists l ON l.id=s.list_id WHERE l.owner_id=%s", (g.user["id"],)).fetchall()
            people = con.execute("SELECT id, username FROM users WHERE id<>%s ORDER BY lower(username)",
                                 (g.user["id"],)).fetchall()
        for row in rows:
            row["shares"] = {str(s["user_id"]): "edit" if s["can_edit"] else "read"
                             for s in shares if s["list_id"] == row["id"]}
        return jsonify(lists=rows, people=people)

    def list_name():
        name = str(body().get("name") or "").strip()[:80]
        if not name:
            abort(400, "Geef de lijst een naam.")
        return name

    @app.post("/api/lists")
    @login_required
    def create_list():
        name = list_name()
        with db.connect() as con:
            row = con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,%s,'custom') "
                              "RETURNING id", (g.user["id"], name)).fetchone()
        return jsonify(row), 201

    @app.put("/api/lists/<int:list_id>")
    @login_required
    def rename_list(list_id):
        name = list_name()
        with db.connect() as con:
            if access(con, list_id, "own")["kind"] == "wishlist":
                abort(400, "De wishlist houdt zijn naam.")
            con.execute("UPDATE lists SET name=%s WHERE id=%s", (name, list_id))
        return jsonify(ok=True)

    @app.delete("/api/lists/<int:list_id>")
    @login_required
    def delete_list(list_id):
        with db.connect() as con:
            if access(con, list_id, "own")["kind"] == "wishlist":
                abort(400, "De wishlist kan niet worden verwijderd.")
            con.execute("DELETE FROM lists WHERE id=%s", (list_id,))
        return jsonify(ok=True)

    @app.put("/api/lists/<int:list_id>/shares/<int:user_id>")
    @login_required
    def share_list(list_id, user_id):
        role = body().get("role")
        if role not in (None, "", "read", "edit"):
            abort(400, "Ongeldige keuze.")
        with db.connect() as con:
            access(con, list_id, "own")
            if user_id == g.user["id"] or not con.execute(
                    "SELECT 1 FROM users WHERE id=%s", (user_id,)).fetchone():
                abort(400, "Onbekende gebruiker.")
            if not role:
                con.execute("DELETE FROM list_shares WHERE list_id=%s AND user_id=%s",
                            (list_id, user_id))
            else:
                con.execute("INSERT INTO list_shares VALUES (%s,%s,%s) ON CONFLICT (list_id, user_id) "
                            "DO UPDATE SET can_edit=EXCLUDED.can_edit",
                            (list_id, user_id, role == "edit"))
        return jsonify(ok=True)

    # ---------- items ----------
    @app.get("/api/lists/<int:list_id>/items")
    @login_required
    def list_items(list_id):
        with db.connect() as con:
            info = access(con, list_id)
            # Van gekoppelde games delen we alleen deze velden, niet locatie of opmerkingen.
            rows = con.execute(
                "SELECT i.id, i.game_id, i.kind, i.notes, "
                "COALESCE(x.title, i.title) AS title, COALESCE(x.platform, i.platform) AS platform, "
                "x.edition, x.completion, c.version AS cover "
                "FROM list_items i LEFT JOIN games x ON x.id=i.game_id "
                "LEFT JOIN covers c ON c.game_id=i.game_id "
                "WHERE i.list_id=%s ORDER BY lower(COALESCE(x.title, i.title)), i.id",
                (list_id,)).fetchall()
        return jsonify(list={k: info[k] for k in ("id", "name", "kind", "owner", "role")}, items=rows)

    @app.post("/api/lists/<int:list_id>/items")
    @login_required
    def add_item(list_id):
        data = body()
        with db.connect() as con:
            if data.get("game_id"):
                # Games uit de collectie koppelen kan alleen de eigenaar van de lijst.
                info = access(con, list_id, "own")
                if info["kind"] == "wishlist":
                    abort(400, "Op de wishlist staan games die je nog niet hebt.")
                if not isinstance(data["game_id"], int) or not con.execute(
                        "SELECT 1 FROM games WHERE id=%s AND owner_id=%s",
                        (data["game_id"], g.user["id"])).fetchone():
                    abort(404, "Game niet gevonden.")
                con.execute("INSERT INTO list_items (list_id, game_id, kind, added_by) "
                            "VALUES (%s,%s,'Game',%s) ON CONFLICT DO NOTHING",
                            (list_id, data["game_id"], g.user["id"]))
            else:
                access(con, list_id, "edit")
                item = free_item(data)
                con.execute("INSERT INTO list_items (list_id, kind, title, platform, notes, added_by) "
                            "VALUES (%s,%s,%s,%s,%s,%s)",
                            (list_id, item["kind"], item["title"], item["platform"], item["notes"],
                             g.user["id"]))
        return jsonify(ok=True), 201

    @app.put("/api/lists/<int:list_id>/items/<int:item_id>")
    @login_required
    def update_item(list_id, item_id):
        data = body()
        with db.connect() as con:
            access(con, list_id, "edit")
            if get_item(con, list_id, item_id)["game_id"]:
                con.execute("UPDATE list_items SET notes=%s WHERE id=%s",
                            (excel.clean_text("remarks", data.get("notes")), item_id))
            else:
                item = free_item(data)
                con.execute("UPDATE list_items SET kind=%s, title=%s, platform=%s, notes=%s "
                            "WHERE id=%s", (item["kind"], item["title"], item["platform"],
                                            item["notes"], item_id))
        return jsonify(ok=True)

    @app.delete("/api/lists/<int:list_id>/items/<int:item_id>")
    @login_required
    def delete_item(list_id, item_id):
        with db.connect() as con:
            access(con, list_id, "edit")
            get_item(con, list_id, item_id)
            con.execute("DELETE FROM list_items WHERE id=%s", (item_id,))
        return jsonify(ok=True)

    @app.delete("/api/lists/<int:list_id>/games/<int:game_id>")
    @login_required
    def remove_game(list_id, game_id):
        with db.connect() as con:
            access(con, list_id, "own")
            con.execute("DELETE FROM list_items WHERE list_id=%s AND game_id=%s", (list_id, game_id))
        return jsonify(ok=True)

    @app.get("/api/games/<int:game_id>/lists")
    @login_required
    def game_lists(game_id):
        with db.connect() as con:
            rows = con.execute(
                "SELECT l.id, l.name, EXISTS(SELECT 1 FROM list_items i WHERE i.list_id=l.id "
                "AND i.game_id=%s) AS member FROM lists l WHERE l.owner_id=%s AND l.kind='custom' "
                "ORDER BY lower(l.name), l.id", (game_id, g.user["id"])).fetchall()
        return jsonify(rows)

    @app.get("/api/lists/<int:list_id>/items/<int:item_id>/cover")
    @login_required
    def item_cover(list_id, item_id):
        with db.connect() as con:
            access(con, list_id)
            game_id = get_item(con, list_id, item_id)["game_id"]
            row = con.execute("SELECT image FROM covers WHERE game_id=%s", (game_id,)).fetchone()
        if not row:
            abort(404, "Geen hoes.")
        response = Response(bytes(row["image"]), mimetype="image/jpeg")
        response.headers["Cache-Control"] = "private, max-age=3600"
        return response

    @app.post("/api/lists/<int:list_id>/items/<int:item_id>/bought")
    @login_required
    def bought(list_id, item_id):
        """Van de wishlist naar de eigen collectie of hardware."""
        with db.connect() as con:
            if access(con, list_id, "own")["kind"] != "wishlist":
                abort(400, "Dit kan alleen vanaf de wishlist.")
            item = get_item(con, list_id, item_id)
            # Eerst verwijderen: twee keer klikken levert zo nooit twee games op.
            if not con.execute("DELETE FROM list_items WHERE id=%s RETURNING id", (item_id,)).fetchone():
                abort(404, "Niet gevonden.")
            if item["kind"] == "Game":
                game = {f: None for _, f in excel.COLUMNS}
                game.update(title=item["title"], platform=item["platform"] or "Onbekend",
                            remarks=item["notes"], completion="Not started",
                            date_added=dt.date.today(), features="")
                insert_game(con, game)
            else:
                con.execute(
                    "INSERT INTO hardware (owner_id, kind, platform, name, status, notes) "
                    "VALUES (%s,%s,%s,%s,'Niet getest',%s)",
                    (g.user["id"], item["kind"], item["platform"], item["title"], item["notes"]))
        return jsonify(kind=item["kind"])
