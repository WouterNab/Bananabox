"""Overzicht van wat is uitgeleend."""
from flask import abort, g, jsonify

import db


def register(app, login_required, game_access):
    @app.get("/api/loans")
    @login_required
    def loans():
        with db.connect() as con:
            rows = con.execute(
                "SELECT 'game' AS type, id, title AS name, platform, loaned_to, date_loaned "
                "FROM games WHERE owner_id=%s AND loaned_to IS NOT NULL "
                "UNION ALL SELECT 'hardware', id, name, platform, loaned_to, date_loaned "
                "FROM hardware WHERE owner_id=%s AND loaned_to IS NOT NULL "
                "ORDER BY date_loaned, name", (g.user["id"], g.user["id"])).fetchall()
        for row in rows:
            row["date_loaned"] = row["date_loaned"].isoformat() if row["date_loaned"] else None
        return jsonify(rows)

    @app.post("/api/loans/<kind>/<int:item_id>/return")
    @login_required
    def returned(kind, item_id):
        with db.connect() as con:
            if kind == "game":
                game_access(con, item_id)
                table = "games"
            elif kind == "hardware":
                if not con.execute("SELECT 1 FROM hardware WHERE id=%s AND owner_id=%s",
                                   (item_id, g.user["id"])).fetchone():
                    abort(404, "Niet gevonden.")
                table = "hardware"
            else:
                abort(404, "Niet gevonden.")
            con.execute(f"UPDATE {table} SET loaned_to=NULL, date_loaned=NULL WHERE id=%s", (item_id,))
        return jsonify(ok=True)
