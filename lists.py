"""Lijsten: games, hardware en de wishlist. Delen met andere gebruikers (lezen of bewerken)."""
import datetime as dt
import json

from flask import abort, g, jsonify, request

import db
import excel
import hardware
import info as gameinfo
from i18n import t
from web import already_done

ITEM_KINDS = ["Game"] + hardware.KINDS
ROLES = ["read", "edit", "own"]
DEFAULTS = (("games", "Mijn collectie"), ("hardware", "Mijn hardware"))


def release(row):
    """Releasedatum uit de opgehaalde informatie, en of die (opnieuw) opgehaald moet worden."""
    data, fetched = row.pop("info"), row.pop("info_fetched")
    data = json.loads(data) if data else {}
    if data.get("for") != gameinfo.key_for({"title": row["title"], "platform": row["platform"] or ""}):
        return None, True
    return data.get("released"), not gameinfo.fresh(data, int(fetched))


def free_item(data, strict=True):
    """Een wens, opgeschoond. Ongeldig: foutmelding, of None als strict uit staat."""
    item = {f: excel.clean_text(f, data.get(f)) for f in ("title", "platform")}
    item["notes"] = excel.clean_text("remarks", data.get("notes"))
    item["kind"] = data.get("kind") or "Game"
    item["barcode"] = excel.clean_barcode(data.get("barcode") or "")
    priority = str(data.get("priority") or "")
    item["priority"] = int(priority) if priority in ("1", "2", "3") else None  # 1 = hoog
    item["max_price"] = excel.clean_money(data.get("max_price"))
    if not item["title"] or item["kind"] not in ITEM_KINDS:
        if not strict:
            return None
        abort(400, "Vul een naam in.")
    return item


def require(role, need):
    """Zonder toegang doen we alsof het niet bestaat."""
    if not role:
        abort(404, "Niet gevonden.")
    if ROLES.index(role) < ROLES.index(need):
        abort(403, "Je mag dit niet wijzigen.")


def share_role(con, list_id):
    share = con.execute("SELECT can_edit FROM list_shares WHERE list_id=%s AND user_id=%s",
                        (list_id, g.user["id"])).fetchone()
    return share and ("edit" if share["can_edit"] else "read")


def access(con, list_id, need="read", kind=None):
    """need: read, edit of own."""
    row = con.execute("SELECT l.*, u.username AS owner FROM lists l "
                      "JOIN users u ON u.id = l.owner_id WHERE l.id=%s", (list_id,)).fetchone()
    role = row and ("own" if row["owner_id"] == g.user["id"] else share_role(con, list_id))
    require(role, need)
    if kind and row["kind"] != kind:
        abort(400, "Dit is het verkeerde soort lijst.")
    row["role"] = role
    return row


def ensure_defaults(con):
    """Elke gebruiker heeft minstens een gameslijst, een hardwarelijst en een wishlist."""
    uid = g.user["id"]
    for kind, name in DEFAULTS:
        con.execute("INSERT INTO lists (owner_id, name, kind, is_default) SELECT %s,%s,%s,TRUE "
                    "WHERE NOT EXISTS (SELECT 1 FROM lists WHERE owner_id=%s AND kind=%s) "
                    "ON CONFLICT DO NOTHING", (uid, t(name), kind, uid, kind))
    con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,'Wishlist','wishlist') "
                "ON CONFLICT DO NOTHING", (uid,))


def target(con, value, kind, need="edit"):
    """De gekozen lijst, of anders de eerste eigen lijst van dit soort."""
    if value in (None, ""):
        ensure_defaults(con)
        value = con.execute("SELECT id FROM lists WHERE owner_id=%s AND kind=%s "
                            "ORDER BY is_default DESC, id LIMIT 1",
                            (g.user["id"], kind)).fetchone()["id"]
    try:
        value = int(value)
    except (TypeError, ValueError):
        abort(400, "Onbekende lijst.")
    return access(con, value, need, kind)


def relink_snapshot(con, list_id):
    """Onthoudt op welke andere lijsten deze games staan, voordat de lijst wordt gewist."""
    return con.execute(
        "SELECT i.list_id, i.notes, i.added_by, x.platform, x.title, x.edition "
        "FROM list_items i JOIN games x ON x.id = i.game_id WHERE x.list_id=%s", (list_id,)).fetchall()


def relink(con, list_id, snapshot):
    """Koppelt na opnieuw importeren dezelfde games weer aan die andere lijsten."""
    def key(game):
        return tuple((game[f] or "").strip().lower() for f in ("platform", "title", "edition"))

    free = {}
    for game in con.execute("SELECT id, platform, title, edition FROM games WHERE list_id=%s "
                            "ORDER BY id", (list_id,)).fetchall():
        free.setdefault(key(game), []).append(game["id"])
    used = {}
    for item in snapshot:
        candidates = free.get(key(item), [])
        index = used.get((item["list_id"], key(item)), 0)
        used[(item["list_id"], key(item))] = index + 1
        if index < len(candidates):
            con.execute(
                "INSERT INTO list_items (list_id, game_id, kind, notes, added_by) "
                "VALUES (%s,%s,'Game',%s,%s)",
                (item["list_id"], candidates[index], item["notes"], item["added_by"]))


def register(app, login_required, insert_game):
    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        return data

    def wishlist(con, list_id, need="read"):
        return access(con, list_id, need, "wishlist")

    def get_item(con, list_id, item_id):
        row = con.execute("SELECT * FROM list_items WHERE id=%s AND list_id=%s",
                          (item_id, list_id)).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    # ---------- lijsten ----------
    @app.get("/api/lists")
    @login_required
    def all_lists():
        with db.connect() as con:
            ensure_defaults(con)
            rows = con.execute(
                "SELECT l.id, l.name, l.kind, u.username AS owner, "
                "CASE WHEN l.owner_id=%s THEN 'own' WHEN s.can_edit THEN 'edit' ELSE 'read' END AS role, "
                "(SELECT count(*) FROM list_items i WHERE i.list_id=l.id) "
                "+ (SELECT count(*) FROM games x WHERE x.list_id=l.id) "
                "+ (SELECT count(*) FROM hardware h WHERE h.list_id=l.id) AS items, "
                "(SELECT count(*) FROM list_items i WHERE i.list_id=l.id AND i.kind<>'Game') AS gear "
                "FROM lists l JOIN users u ON u.id=l.owner_id "
                "LEFT JOIN list_shares s ON s.list_id=l.id AND s.user_id=%s "
                "WHERE l.owner_id=%s OR s.user_id IS NOT NULL "
                "ORDER BY CASE l.kind WHEN 'games' THEN 0 WHEN 'hardware' THEN 1 ELSE 2 END, "
                "l.is_default DESC, lower(l.name), l.id",
                (g.user["id"], g.user["id"], g.user["id"])).fetchall()
            shares = con.execute(
                "SELECT s.list_id, s.user_id, s.can_edit FROM list_shares s "
                "JOIN lists l ON l.id=s.list_id WHERE l.owner_id=%s", (g.user["id"],)).fetchall()
            # Alleen met wie je al deelt: anderen zoek je zelf op naam of adres.
            people = con.execute(
                "SELECT DISTINCT u.id, u.username, lower(u.username) AS sorted FROM users u "
                "JOIN list_shares s ON s.user_id=u.id JOIN lists l ON l.id=s.list_id "
                "WHERE l.owner_id=%s ORDER BY sorted", (g.user["id"],)).fetchall()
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
        kind = body().get("kind")
        if kind not in ("games", "hardware"):
            abort(400, "Kies of het een lijst voor games of hardware is.")
        with db.connect() as con:
            ensure_defaults(con)
            row = con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,%s,%s) "
                              "RETURNING id", (g.user["id"], name, kind)).fetchone()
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
        """Verwijdert ook de games of hardware die in deze lijst thuishoren."""
        with db.connect() as con:
            # Voorkomt dat twee verzoeken samen de laatste twee lijsten verwijderen.
            con.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (g.user["id"],))
            kind = access(con, list_id, "own")["kind"]
            if kind == "wishlist":
                abort(400, "De wishlist kan niet worden verwijderd.")
            if con.execute("SELECT count(*) AS n FROM lists WHERE owner_id=%s AND kind=%s",
                           (g.user["id"], kind)).fetchone()["n"] < 2:
                abort(400, "Dit is je enige lijst van dit soort. Maak eerst een andere.")
            con.execute("DELETE FROM lists WHERE id=%s", (list_id,))
        return jsonify(ok=True)

    def save_share(con, list_id, user_id, role):
        con.execute("INSERT INTO list_shares VALUES (%s,%s,%s) ON CONFLICT (list_id, user_id) "
                    "DO UPDATE SET can_edit=EXCLUDED.can_edit", (list_id, user_id, role == "edit"))

    @app.post("/api/lists/<int:list_id>/shares")
    @login_required
    def share_with(list_id):
        who = str(body().get("who") or "").strip().lower()
        role = body().get("role")
        if role not in ("read", "edit") or not who:
            abort(400, "Vul een gebruikersnaam of Google-adres in.")
        with db.connect() as con:
            access(con, list_id, "own")
            # Eerst op naam, zodat niemand zich via een adres als een ander kan voordoen.
            found = con.execute(
                "SELECT id, username FROM users WHERE approved AND id<>%s "
                "AND (lower(username)=%s OR lower(email)=%s) "
                "ORDER BY lower(username)<>%s LIMIT 1", (g.user["id"], who, who, who)).fetchone()
            if not found:
                abort(404, "Geen gebruiker gevonden met die naam of dat adres.")
            save_share(con, list_id, found["id"], role)
        return jsonify(username=found["username"])

    @app.put("/api/lists/<int:list_id>/shares/<int:user_id>")
    @login_required
    def share_list(list_id, user_id):
        role = body().get("role")
        if role not in (None, "", "read", "edit"):
            abort(400, "Ongeldige keuze.")
        with db.connect() as con:
            access(con, list_id, "own")
            if user_id == g.user["id"] or not con.execute(
                    "SELECT 1 FROM users WHERE id=%s AND approved", (user_id,)).fetchone():
                abort(400, "Onbekende gebruiker.")
            if not role:
                con.execute("DELETE FROM list_shares WHERE list_id=%s AND user_id=%s",
                            (list_id, user_id))
            else:
                save_share(con, list_id, user_id, role)
        return jsonify(ok=True)

    # ---------- games op een extra lijst ----------
    @app.post("/api/lists/<int:list_id>/games/<int:game_id>")
    @login_required
    def link_game(list_id, game_id):
        with db.connect() as con:
            access(con, list_id, "own", "games")
            game = con.execute("SELECT list_id FROM games WHERE id=%s AND owner_id=%s",
                               (game_id, g.user["id"])).fetchone()
            if not game:
                abort(404, "Game niet gevonden.")
            if game["list_id"] != list_id:
                con.execute("INSERT INTO list_items (list_id, game_id, kind, added_by) "
                            "VALUES (%s,%s,'Game',%s) ON CONFLICT DO NOTHING",
                            (list_id, game_id, g.user["id"]))
        return jsonify(ok=True), 201

    @app.delete("/api/lists/<int:list_id>/games/<int:game_id>")
    @login_required
    def unlink_game(list_id, game_id):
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
                "AND i.game_id=x.id) AS member FROM lists l JOIN games x ON x.owner_id=l.owner_id "
                "WHERE x.id=%s AND l.owner_id=%s AND l.kind='games' AND l.id<>x.list_id "
                "ORDER BY lower(l.name), l.id", (game_id, g.user["id"])).fetchall()
        return jsonify(rows)

    # ---------- wishlist ----------
    @app.get("/api/lists/<int:list_id>/items")
    @login_required
    def list_items(list_id):
        with db.connect() as con:
            info = wishlist(con, list_id)
            rows = con.execute(
                "SELECT i.id, i.kind, i.title, i.platform, i.notes, i.barcode, i.priority, "
                "i.max_price, p.version AS photo, p.credit, n.data AS info, n.fetched AS info_fetched "
                "FROM list_items i LEFT JOIN item_images p ON p.item_id = i.id "
                "LEFT JOIN item_info n ON n.item_id = i.id WHERE i.list_id=%s "
                "ORDER BY i.priority NULLS LAST, lower(i.title), i.id", (list_id,)).fetchall()
        for row in rows:
            row["max_price"] = None if row["max_price"] is None else float(row["max_price"])
            row["released"], row["stale"] = release(row)
        return jsonify(list={k: info[k] for k in ("id", "name", "kind", "owner", "role")}, items=rows)

    @app.post("/api/lists/<int:list_id>/items")
    @login_required
    def add_item(list_id):
        item = free_item(body())
        with db.connect() as con:
            wishlist(con, list_id, "edit")
            if already_done(con):
                return jsonify(ok=True), 200
            con.execute("INSERT INTO list_items (list_id, kind, title, platform, notes, barcode, "
                        "priority, max_price, added_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (list_id, item["kind"], item["title"], item["platform"], item["notes"],
                         item["barcode"], item["priority"], item["max_price"], g.user["id"]))
        return jsonify(ok=True), 201

    @app.put("/api/lists/<int:list_id>/items/<int:item_id>")
    @login_required
    def update_item(list_id, item_id):
        data = body()
        item = free_item(data)
        with db.connect() as con:
            wishlist(con, list_id, "edit")
            old = get_item(con, list_id, item_id)
            if "barcode" not in data:
                item["barcode"] = old["barcode"]
            con.execute("UPDATE list_items SET kind=%s, title=%s, platform=%s, notes=%s, "
                        "barcode=%s, priority=%s, max_price=%s WHERE id=%s",
                        (item["kind"], item["title"], item["platform"], item["notes"],
                         item["barcode"], item["priority"], item["max_price"], item_id))
        return jsonify(ok=True)

    @app.delete("/api/lists/<int:list_id>/items/<int:item_id>")
    @login_required
    def delete_item(list_id, item_id):
        with db.connect() as con:
            wishlist(con, list_id, "edit")
            get_item(con, list_id, item_id)
            con.execute("DELETE FROM list_items WHERE id=%s", (item_id,))
        return jsonify(ok=True)

    @app.post("/api/lists/<int:list_id>/items/<int:item_id>/bought")
    @login_required
    def bought(list_id, item_id):
        """Van de wishlist naar een eigen games- of hardwarelijst."""
        chosen = (request.get_json(silent=True) or {}).get("list_id")
        with db.connect() as con:
            wishlist(con, list_id, "own")
            item = get_item(con, list_id, item_id)
            is_game = item["kind"] == "Game"
            to = target(con, chosen, "games" if is_game else "hardware", "own")
            image = con.execute("SELECT image, version, credit FROM item_images WHERE item_id=%s",
                                (item_id,)).fetchone()
            known = con.execute("SELECT data, fetched FROM item_info WHERE item_id=%s",
                                (item_id,)).fetchone()
            # Eerst verwijderen: twee keer klikken levert zo nooit twee games op.
            if not con.execute("DELETE FROM list_items WHERE id=%s RETURNING id", (item_id,)).fetchone():
                abort(404, "Niet gevonden.")
            if is_game:
                game = {f: None for _, f in excel.COLUMNS}
                game.update(title=item["title"], platform=item["platform"] or t("Onbekend"),
                            remarks=item["notes"], completion="Not started",
                            date_added=dt.date.today(), features="", playing=False,
                            barcode=item["barcode"])
                new_id = insert_game(con, game, to)
                if image:
                    con.execute("INSERT INTO covers VALUES (%s,%s,%s)",
                                (new_id, image["image"], image["version"]))
                if known:
                    con.execute("INSERT INTO game_info VALUES (%s,%s,%s)",
                                (new_id, known["data"], known["fetched"]))
            else:
                new_id = con.execute(
                    "INSERT INTO hardware (owner_id, list_id, kind, platform, name, status, notes, barcode) "
                    "VALUES (%s,%s,%s,%s,%s,'Niet getest',%s,%s) RETURNING id",
                    (g.user["id"], to["id"], item["kind"], item["platform"], item["title"],
                     item["notes"], item["barcode"])).fetchone()["id"]
                if image:
                    con.execute("INSERT INTO hardware_images VALUES (%s,%s,%s,%s)",
                                (new_id, image["image"], image["version"], image["credit"]))
        return jsonify(kind=item["kind"], list=to["name"])
