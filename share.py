"""Een wishlist of gameslijst delen met een link, voor wie geen account heeft.

Staat standaard uit. Wie de link heeft kan alleen kijken, en ziet geen prijzen, notities of
streepjescodes. Uitzetten maakt de link meteen ongeldig.
"""
import os
import secrets
import time

from flask import Response, abort, g, jsonify, render_template, request

import commons
import db
import i18n
import lists
from web import login_required

# De games van een lijst, ook de games uit een andere eigen lijst die erin staan.
IN_LIST = ("(games.list_id=%s OR games.id IN "
           "(SELECT game_id FROM list_items WHERE list_id=%s AND game_id IS NOT NULL))")


def register(app):
    def address(token):
        base = os.environ.get("PUBLIC_URL", "").strip() or request.url_root
        return f"{base.rstrip('/')}/delen/{token}"

    @app.route("/api/lists/<int:list_id>/link", methods=["GET", "PUT", "DELETE"])
    @login_required
    def share_link(list_id):
        with db.connect() as con:
            if lists.access(con, list_id, "own")["kind"] not in ("wishlist", "games"):
                abort(400, "Dit is het verkeerde soort lijst.")
            if request.method == "PUT":
                con.execute("INSERT INTO share_links (list_id, token, created) VALUES (%s,%s,%s) "
                            "ON CONFLICT (list_id) DO NOTHING",
                            (list_id, secrets.token_urlsafe(24), int(time.time())))
            elif request.method == "DELETE":
                con.execute("DELETE FROM share_links WHERE list_id=%s", (list_id,))
            row = con.execute("SELECT token FROM share_links WHERE list_id=%s", (list_id,)).fetchone()
        return jsonify(url=address(row["token"]) if row else None)

    def shared(con, token):
        row = con.execute(
            "SELECT s.list_id, l.kind, l.name, u.username FROM share_links s JOIN lists l ON l.id = s.list_id "
            "JOIN users u ON u.id = l.owner_id WHERE s.token=%s AND u.approved", (token,)).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    def wishes(con, list_id):
        # Bewust alleen deze velden: geen prijzen, notities of streepjescodes.
        rows = con.execute(
            "SELECT i.id, i.kind, i.title, i.platform, p.version AS photo, "
            "n.data AS info, n.fetched AS info_fetched FROM list_items i "
            "LEFT JOIN item_images p ON p.item_id = i.id LEFT JOIN item_info n ON n.item_id = i.id "
            "WHERE i.list_id=%s ORDER BY i.priority NULLS LAST, lower(i.title), i.id",
            (list_id,)).fetchall()
        today = time.strftime("%Y-%m-%d")
        for row in rows:
            released, _ = lists.release(row)
            row["coming"] = (f"{released[8:]}-{released[5:7]}-{released[:4]}"
                             if row["kind"] == "Game" and released and released >= today else None)
        groups = [("Games", [r for r in rows if r["kind"] == "Game"]),
                  ("Hardware", [r for r in rows if r["kind"] != "Game"])]
        return [x for x in groups if x[1]]

    def collection(con, list_id):
        # Alleen titel, platform en cover: niets over waarde, plek of aan wie iets is uitgeleend.
        rows = con.execute(
            "SELECT games.id, games.title, games.platform, covers.version AS photo FROM games "
            "LEFT JOIN covers ON covers.game_id = games.id WHERE " + IN_LIST +
            " ORDER BY lower(title), platform, covers.version IS NULL, games.id",
            (list_id, list_id)).fetchall()
        found = {}
        for row in rows:  # dubbele exemplaren één keer, met het aantal
            key = (row["title"].lower(), row["platform"])
            if key in found:
                found[key]["count"] += 1
            else:
                found[key] = dict(row, kind="Game", coming=None, count=1)
        return [(None, list(found.values()))] if found else []

    @app.get("/delen/<token>")
    def shared_page(token):
        with db.connect() as con:
            found = shared(con, token)
            wishlist = found["kind"] == "wishlist"
            groups = (wishes if wishlist else collection)(con, found["list_id"])
        name = found["username"]
        owner = None if "@" in name else name  # nooit een e-mailadres tonen
        if wishlist:
            title = i18n.t("Verlanglijstje van {0}", owner) if owner else i18n.t("Verlanglijstje")
        else:
            title = found["name"]
        return render_template("share.html", token=token, groups=groups, title=title,
                               owner=None if wishlist else owner,
                               total=None if wishlist else sum(len(g_) for _, g_ in groups))

    @app.get("/delen/<token>/cover/<int:item_id>")
    def shared_cover(token, item_id):
        with db.connect() as con:
            found = shared(con, token)
            if found["kind"] == "wishlist":
                row = con.execute(
                    "SELECT p.image FROM item_images p JOIN list_items i ON i.id = p.item_id "
                    "WHERE i.id=%s AND i.list_id=%s", (item_id, found["list_id"])).fetchone()
            else:
                row = con.execute(
                    "SELECT covers.image FROM covers JOIN games ON games.id = covers.game_id "
                    "WHERE games.id=%s AND " + IN_LIST,
                    (item_id, found["list_id"], found["list_id"])).fetchone()
        if not row:
            abort(404, "Geen foto.")
        image = bytes(row["image"])
        return Response(image, mimetype=commons.image_type(image))
