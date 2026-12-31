"""De wishlist delen met een link, voor wie geen account heeft (bijvoorbeeld een verjaardagslijstje).

Staat standaard uit. Wie de link heeft kan alleen kijken, en ziet geen prijzen, notities of
streepjescodes. Uitzetten maakt de link meteen ongeldig.
"""
import os
import secrets
import time

from flask import Response, abort, g, jsonify, render_template, request

import commons
import db
import lists
from web import login_required


def register(app):
    def address(token):
        base = os.environ.get("PUBLIC_URL", "").strip() or request.url_root
        return f"{base.rstrip('/')}/delen/{token}"

    @app.route("/api/lists/<int:list_id>/link", methods=["GET", "PUT", "DELETE"])
    @login_required
    def share_link(list_id):
        with db.connect() as con:
            lists.access(con, list_id, "own", "wishlist")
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
            "SELECT s.list_id, u.username FROM share_links s JOIN lists l ON l.id = s.list_id "
            "JOIN users u ON u.id = l.owner_id WHERE s.token=%s AND u.approved", (token,)).fetchone()
        if not row:
            abort(404, "Niet gevonden.")
        return row

    @app.get("/delen/<token>")
    def shared_page(token):
        with db.connect() as con:
            found = shared(con, token)
            # Bewust alleen deze velden: geen prijzen, notities of streepjescodes.
            rows = con.execute(
                "SELECT i.id, i.kind, i.title, i.platform, p.version AS photo, "
                "n.data AS info, n.fetched AS info_fetched FROM list_items i "
                "LEFT JOIN item_images p ON p.item_id = i.id LEFT JOIN item_info n ON n.item_id = i.id "
                "WHERE i.list_id=%s ORDER BY i.priority NULLS LAST, lower(i.title), i.id",
                (found["list_id"],)).fetchall()
        today = time.strftime("%Y-%m-%d")
        for row in rows:
            released, _ = lists.release(row)
            row["coming"] = (f"{released[8:]}-{released[5:7]}-{released[:4]}"
                             if row["kind"] == "Game" and released and released >= today else None)
        groups = [("Games", [r for r in rows if r["kind"] == "Game"]),
                  ("Hardware", [r for r in rows if r["kind"] != "Game"])]
        name = found["username"]
        return render_template("share.html", token=token, groups=[x for x in groups if x[1]],
                               owner=None if "@" in name else name)  # nooit een e-mailadres tonen

    @app.get("/delen/<token>/cover/<int:item_id>")
    def shared_cover(token, item_id):
        with db.connect() as con:
            found = shared(con, token)
            row = con.execute("SELECT p.image FROM item_images p JOIN list_items i ON i.id = p.item_id "
                              "WHERE i.id=%s AND i.list_id=%s", (item_id, found["list_id"])).fetchone()
        if not row:
            abort(404, "Geen foto.")
        image = bytes(row["image"])
        return Response(image, mimetype=commons.image_type(image))
