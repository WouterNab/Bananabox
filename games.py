"""Games: rechten, lezen, opslaan en hoesfoto's."""
import time

from flask import Response, abort, g, jsonify, request

import db
import excel
import info
import lists
import uploads
from web import already_done, floats, login_required

FIELDS = [f for _, f in excel.COLUMNS]
# Dit zien meelezers niet.
PRIVATE = ("location", "remarks", "price", "value", "market", "loaned_to", "date_loaned")
# Deze velden kun je ook zonder verbinding aanpassen.
OFFLINE_FIELDS = ("completion", "location", "loaned_to", "date_loaned", "date_completed",
                  "playing", "rating", "remarks")


def clean_field(field, value):
    if field in ("date_loaned", "date_completed"):
        return excel.clean_date(value)
    if field == "playing":
        return excel.clean_flag(value)
    if field == "rating":
        return excel.clean_rating(value)
    return excel.clean_text(field, value)

def game_json(row, role):
    for field in ("date_added", "date_completed", "date_loaned"):
        row[field] = row[field].isoformat() if row[field] else None
    floats(row)
    price, listings, checked = (row.pop(k, None) for k in ("market_price", "market_listings", "market_checked"))
    row["market"] = None if price is None else {"price": float(price), "listings": listings, "checked": checked}
    row.update(info.brief(row.pop("info", None), row))
    row["features"] = [f for f in row["features"].split(",") if f]
    row.pop("owner_id", None)
    row["own"], row["can_edit"] = role == "own", role != "read"
    if role == "read":  # meelezers zien niet waar iets ligt of wat je erbij schreef
        row.update(dict.fromkeys(PRIVATE))
    return row

def clean_game(data):
    """Alle velden van een game, opgeschoond. Controleert niet of titel en platform er zijn."""
    game = {f: excel.clean_text(f, data.get(f)) for f in excel.TEXT_FIELDS}
    game["players"] = excel.clean_players(data.get("players"))
    game["date_added"] = excel.clean_date(data.get("date_added"))
    game["date_completed"] = excel.clean_date(data.get("date_completed"))
    for field in excel.MONEY_FIELDS:
        game[field] = excel.clean_money(data.get(field))
    game["date_loaned"] = excel.loan_date(game["loaned_to"], data.get("date_loaned"))
    game["rating"] = excel.clean_rating(data.get("rating"))
    game["playing"] = excel.clean_flag(data.get("playing"))
    chosen = data.get("features") or []
    game["features"] = ",".join(f for f in excel.FEATURES if f in chosen)
    return game

def read_payload():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400, "Ongeldige gegevens.")
    game = clean_game(data)
    if not game["title"] or not game["platform"]:
        abort(400, "Titel en platform zijn verplicht.")
    return game, data.get("list_id")

def insert_game(con, game, to):
    cols = FIELDS + ["features", "owner_id", "list_id"]
    return con.execute(
        f"INSERT INTO games ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
        "RETURNING id",
        [game[f] for f in FIELDS] + [game["features"], to["owner_id"], to["id"]]).fetchone()["id"]

def game_access(con, game_id, need="edit"):
    """Rechten komen van de lijst waarin de game thuishoort."""
    row = con.execute("SELECT * FROM games WHERE id=%s", (game_id,)).fetchone()
    role = None
    if row and row["owner_id"] == g.user["id"]:
        role = "own"
    elif row:
        role = lists.share_role(con, row["list_id"])
        # Staat de game als extra op een gedeelde lijst, dan alleen meelezen.
        if not role and con.execute(
                "SELECT 1 FROM list_items i JOIN list_shares s ON s.list_id=i.list_id "
                "WHERE i.game_id=%s AND s.user_id=%s", (game_id, g.user["id"])).fetchone():
            role = "read"
    lists.require(role, need)
    row["role"] = role
    return row

def visible_games(con, chosen):
    """De games van een lijst (ook de extra's), of alle eigen games; elk met de rol."""
    select = ("SELECT games.*, covers.version AS cover, game_info.data AS info, p.price AS market_price, "
              "p.listings AS market_listings, p.checked AS market_checked FROM games "
              "LEFT JOIN covers ON covers.game_id = games.id "
              "LEFT JOIN game_prices p ON p.game_id = games.id "
              "LEFT JOIN game_info ON game_info.game_id = games.id WHERE ")
    order = " ORDER BY lower(title), platform, games.id"
    if chosen == "all":
        rows = con.execute(select + "owner_id=%s" + order, (g.user["id"],)).fetchall()
        return [(r, "own") for r in rows]
    chosen_list = lists.target(con, chosen, "games", "read")
    rows = con.execute(
        select + "games.list_id=%s OR games.id IN "
        "(SELECT game_id FROM list_items WHERE list_id=%s AND game_id IS NOT NULL)" + order,
        (chosen_list["id"], chosen_list["id"])).fetchall()
    shares = {s["list_id"]: "edit" if s["can_edit"] else "read" for s in con.execute(
        "SELECT list_id, can_edit FROM list_shares WHERE user_id=%s",
        (g.user["id"],)).fetchall()}
    return [(r, "own" if r["owner_id"] == g.user["id"] else shares.get(r["list_id"], "read"))
            for r in rows]


def register(app):
    @app.get("/api/games")
    @login_required
    def list_games():
        with db.connect() as con:
            found = visible_games(con, request.args.get("list", "all"))
        return jsonify([game_json(row, role) for row, role in found])

    @app.post("/api/games")
    @login_required
    def add_game():
        game, list_id = read_payload()
        with db.connect() as con:
            if already_done(con):
                return jsonify(ok=True), 200
            new_id = insert_game(con, game, lists.target(con, list_id, "games"))
        return jsonify(id=new_id), 201

    @app.post("/api/games/bulk")
    @login_required
    def bulk_update():
        """Zelfde locatie, status of lijst voor meerdere games; alles of niets."""
        data = request.get_json(silent=True)
        ids = data.get("ids") if isinstance(data, dict) else None
        changes = data.get("changes") if isinstance(data, dict) else None
        if (not isinstance(ids, list) or not ids or len(ids) > 20000
                or not all(type(i) is int for i in ids) or not isinstance(changes, dict)
                or not changes or not set(changes) <= {"location", "completion", "list_id"}):
            abort(400, "Ongeldige gegevens.")
        values = {f: excel.clean_text(f, changes[f]) for f in ("location", "completion") if f in changes}
        ids = list(dict.fromkeys(ids))
        with db.connect() as con:
            moving = changes.get("list_id") not in (None, "")
            to = lists.target(con, changes["list_id"], "games", "own")["id"] if moving else None
            for game_id in ids:
                game_access(con, game_id, "own" if moving else "edit")
            if moving:
                values["list_id"] = to
                con.execute("DELETE FROM list_items WHERE list_id=%s AND game_id=ANY(%s)", (to, ids))
            if not values:
                abort(400, "Niets om te wijzigen.")
            con.execute(f"UPDATE games SET {','.join(c + '=%s' for c in values)} WHERE id=ANY(%s)",
                        [*values.values(), ids])
        return jsonify(changed=len(ids))

    @app.put("/api/games/<int:game_id>")
    @login_required
    def update_game(game_id):
        game, list_id = read_payload()
        cols = FIELDS + ["features", "list_id"]
        with db.connect() as con:
            current = game_access(con, game_id)
            game["list_id"] = current["list_id"]
            if list_id not in (None, "") and str(list_id) != str(current["list_id"]):
                lists.require(current["role"], "own")  # verplaatsen kan alleen de eigenaar
                game["list_id"] = lists.target(con, list_id, "games", "own")["id"]
                con.execute("DELETE FROM list_items WHERE game_id=%s AND list_id=%s",
                            (game_id, game["list_id"]))
            con.execute(f"UPDATE games SET {','.join(c + '=%s' for c in cols)} WHERE id=%s",
                        [game[c] for c in cols] + [game_id])
        return jsonify(id=game_id)

    @app.patch("/api/games/<int:game_id>")
    @login_required
    def patch_game(game_id):
        """Alleen de gewijzigde velden, van een wijziging die offline is gemaakt.

        'base' is wat het toestel zag. Staat er nu iets anders, dan vragen we wat je wilt.
        """
        data = request.get_json(silent=True)
        changes = data.get("changes") if isinstance(data, dict) else None
        base = data.get("base") if isinstance(data, dict) else None
        if (not isinstance(changes, dict) or not isinstance(base, dict) or not changes
                or not set(changes) <= set(OFFLINE_FIELDS)):
            abort(400, "Ongeldige gegevens.")
        with db.connect() as con:
            game_access(con, game_id)
            current = con.execute("SELECT * FROM games WHERE id=%s FOR UPDATE", (game_id,)).fetchone()
            values = {f: clean_field(f, v) for f, v in changes.items()}
            conflict = {}
            for field, value in values.items():
                now = current[field]
                if now != value and now != clean_field(field, base.get(field)):
                    conflict[field] = now.isoformat() if hasattr(now, "isoformat") else now
            if conflict:
                return jsonify(conflict=conflict), 409
            con.execute(f"UPDATE games SET {','.join(f + '=%s' for f in values)} WHERE id=%s",
                        [*values.values(), game_id])
        return jsonify(id=game_id)

    @app.delete("/api/games/<int:game_id>")
    @login_required
    def delete_game(game_id):
        with db.connect() as con:
            game_access(con, game_id)
            con.execute("DELETE FROM games WHERE id=%s", (game_id,))
        return jsonify(ok=True)

    # ---------- hoesfoto's ----------
    @app.get("/api/games/<int:game_id>/cover")
    @login_required
    def get_cover(game_id):
        with db.connect() as con:
            game_access(con, game_id, "read")
            row = con.execute("SELECT image FROM covers WHERE game_id=%s", (game_id,)).fetchone()
        if not row:
            abort(404, "Geen hoes.")
        response = Response(bytes(row["image"]), mimetype="image/jpeg")
        response.headers["Cache-Control"] = "private, max-age=31536000"
        return response

    @app.put("/api/games/<int:game_id>/cover")
    @login_required
    def put_cover(game_id):
        image = uploads.photo()
        with db.connect() as con:
            game_access(con, game_id)
            con.execute(
                "INSERT INTO covers VALUES (%s,%s,%s) ON CONFLICT (game_id) "
                "DO UPDATE SET image=EXCLUDED.image, version=EXCLUDED.version",
                (game_id, image, int(time.time() * 1000)))
        return jsonify(ok=True)

    @app.delete("/api/games/<int:game_id>/cover")
    @login_required
    def delete_cover(game_id):
        with db.connect() as con:
            game_access(con, game_id)
            con.execute("DELETE FROM covers WHERE game_id=%s", (game_id,))
        return jsonify(ok=True)
