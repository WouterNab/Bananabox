"""Importeren en exporteren via Excel."""
import io
import json
import re
from functools import partial

from flask import abort, g, jsonify, request, send_file

import db
import i18n
import excel
import hardware_excel
import importer
import lists
from games import FIELDS, PRIVATE, insert_game, visible_games
from web import floats, login_required

def register(app):
    # ---------- import en export ----------
    def read_upload():
        upload = request.files.get("file")
        if not upload:
            abort(400, "Kies eerst een bestand.")
        content, present = upload.read(), set()
        try:
            games, warnings = excel.read_workbook(io.BytesIO(content), present)
        except Exception as exc:  # kapot of verkeerd bestand
            message = str(exc) if isinstance(exc, ValueError) else "Dit is geen geldig .xlsx-bestand."
            abort(400, message)
        if not games:
            abort(400, "Geen games gevonden in het bestand.")
        return content, games, warnings, present

    def collection(con, list_id):
        rows = con.execute("SELECT * FROM games WHERE list_id=%s ORDER BY id",
                           (list_id,)).fetchall()
        for row in rows:
            row["features"] = [f for f in row["features"].split(",") if f]
            floats(row)
        return rows

    def stored(game):
        return {**game, "features": ",".join(game["features"])}

    @app.post("/api/import/preview")
    @login_required
    def import_preview():
        content, games, warnings, present = read_upload()
        with db.connect() as con:
            to = lists.target(con, request.form.get("list_id"), "games", "own")
            current = collection(con, to["id"])
        diff = importer.compare(current, games, present)
        return jsonify(
            fingerprint=importer.fingerprint(current, content), list=to["name"],
            current=len(current), total=len(games), same=diff["same"],
            changed=[{k: c[k] for k in ("id", "title", "platform", "changes")}
                     for c in diff["changed"]],
            new=[{"index": n["index"], **{k: n["game"][k] for k in ("title", "platform", "edition")}}
                 for n in diff["new"]],
            removed=[{k: r[k] for k in ("id", "title", "platform", "edition")}
                     for r in diff["removed"]],
            warnings=[i18n.message(w) for w in warnings[:20]])

    @app.post("/api/import")
    @login_required
    def import_excel():
        """mode: wipe (alles vervangen), overwrite (bestand wint) of select (eigen keuze)."""
        content, games, warnings, present = read_upload()
        mode = request.form.get("mode", "overwrite")
        if mode not in ("wipe", "overwrite", "select"):
            abort(400, "Onbekende importkeuze.")
        added, updated, deleted = [], [], []
        with db.connect() as con:  # één transactie: alles of niets
            # Voorkom dat twee imports van dezelfde gebruiker elkaar kruisen.
            con.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (g.user["id"],))
            to = lists.target(con, request.form.get("list_id"), "games", "own")
            current = collection(con, to["id"])
            if mode == "wipe":
                on_lists = lists.relink_snapshot(con, to["id"])
                con.execute("DELETE FROM games WHERE list_id=%s", (to["id"],))
                deleted, added = current, games
            else:
                diff = importer.compare(current, games, present)
                added = [n["game"] for n in diff["new"]]
                updated = diff["changed"]
                if mode == "select":
                    if request.form.get("fingerprint") != importer.fingerprint(current, content):
                        abort(400, "De lijst of het bestand is intussen gewijzigd. "
                                   "Bekijk de verschillen opnieuw.")
                    try:
                        chosen = set(json.loads(request.form.get("selected", "[]")))
                    except (ValueError, TypeError):
                        abort(400, "Ongeldige selectie.")
                    added = [n["game"] for n in diff["new"] if f"n{n['index']}" in chosen]
                    updated = [c for c in updated if f"c{c['id']}" in chosen]
                    deleted = [r for r in diff["removed"] if f"r{r['id']}" in chosen]
                cols = FIELDS + ["features"]
                for change in updated:
                    game = stored(change["game"])
                    con.execute(f"UPDATE games SET {','.join(c + '=%s' for c in cols)} "
                                "WHERE id=%s AND list_id=%s",
                                [game[c] for c in cols] + [change["id"], to["id"]])
                for game in deleted:
                    con.execute("DELETE FROM games WHERE id=%s AND list_id=%s",
                                (game["id"], to["id"]))
            for game in added:
                insert_game(con, stored(game), to)
            if mode == "wipe":
                lists.relink(con, to["id"], on_lists)
        return jsonify(imported=len(added), updated=len(updated), deleted=len(deleted),
                       warnings=[i18n.message(w) for w in warnings[:20]])

    @app.get("/api/export")
    @login_required
    def export_excel():
        chosen, name = request.args.get("list", "all"), "Game_Database"
        with db.connect() as con:
            found = visible_games(con, chosen)
            if chosen != "all":
                title = lists.target(con, chosen, "games", "read")["name"]
                name = re.sub(r"[^\w -]", "", title).strip() or name
        rows = []
        for row, role in found:
            row["features"] = row["features"].split(",")
            floats(row)
            if role == "read":
                row.update(dict.fromkeys(PRIVATE))
            rows.append(row)
        extra = None
        if request.args.get("hardware") == "1":  # alleen je eigen hardware
            with db.connect() as con:
                items = con.execute("SELECT * FROM hardware WHERE owner_id=%s "
                                    "ORDER BY list_id, lower(name), id", (g.user["id"],)).fetchall()
            for item in items:
                floats(item)
            extra = partial(hardware_excel.add_sheet, items=items)
        return send_file(excel.write_workbook(rows, extra), as_attachment=True,
                         download_name=name + ".xlsx",
                         mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    @app.post("/api/hardware/import")
    @login_required
    def import_hardware():
        upload = request.files.get("file")
        if not upload:
            abort(400, "Kies eerst een bestand.")
        try:
            items, warnings = hardware_excel.read(io.BytesIO(upload.read()))
        except Exception as exc:  # kapot of verkeerd bestand
            abort(400, str(exc) if isinstance(exc, ValueError) else "Dit is geen geldig .xlsx-bestand.")
        if not items:
            abort(400, "Geen hardware gevonden in het bestand.")
        with db.connect() as con:  # één transactie: alles of niets
            con.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (g.user["id"],))
            to = lists.target(con, request.form.get("list_id"), "hardware", "own")
            added, updated, deleted = hardware_excel.store(
                con, items, to, request.form.get("exact") == "1")
        return jsonify(imported=added, updated=updated, deleted=deleted, warnings=[i18n.message(w) for w in warnings[:20]])
