import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
from datetime import timedelta
from functools import wraps

from flask import (Flask, Response, abort, g, jsonify, redirect,
                   render_template, request, send_file, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import barcode
import coverjob
import db
import excel
import frontcover
import google_login
import hardware
import hardware_excel
import igdb
import importer
import info
import infojob
import lists
import loans
import series

FIELDS = [f for _, f in excel.COLUMNS]
MIN_PASSWORD = 8
PREFERENCES = ("covers", "edit_lock")
# Wat meelezers op een gedeelde lijst niet zien.
PRIVATE = ("location", "remarks", "price", "value", "loaned_to", "date_loaned")


def floats(row):
    for field in excel.MONEY_FIELDS:
        row[field] = None if row[field] is None else float(row[field])


def create_app():
    app = Flask(__name__)
    # Versie achter elk bestand, zodat een browser of proxy na een update geen oude code toont.
    digest = hashlib.sha256()
    for entry in sorted(os.scandir(app.static_folder), key=lambda e: e.name):
        with open(entry.path, "rb") as f:
            digest.update(f.read())
    app.jinja_env.globals["v"] = digest.hexdigest()[:10]
    db.wait_and_migrate()
    with db.connect() as con:
        con.execute("INSERT INTO settings VALUES ('secret', %s) ON CONFLICT DO NOTHING",
                    (secrets.token_hex(32),))
        app.secret_key = con.execute(
            "SELECT value FROM settings WHERE key='secret'").fetchone()["value"]
        if not con.execute("SELECT 1 FROM users LIMIT 1").fetchone():
            password = os.environ.get("ADMIN_PASSWORD", "")
            if len(password) < MIN_PASSWORD:
                raise RuntimeError("ADMIN_PASSWORD moet minimaal 8 tekens zijn.")
            con.execute(
                "INSERT INTO users (username, password_hash, is_admin) VALUES (%s,%s,TRUE)",
                (os.environ.get("ADMIN_USER", "").strip() or "admin", generate_password_hash(password)))

    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
        PERMANENT_SESSION_LIFETIME=timedelta(days=60),
        # Anders kan een traag antwoord van vóór het uitloggen de oude sessie terugzetten.
        SESSION_REFRESH_EACH_REQUEST=False,
        MAX_CONTENT_LENGTH=12 * 1024 * 1024,
    )
    failures = {}  # (ip, naam) -> tijdstippen; per proces (1 gunicorn-worker)

    def csrf_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    @app.before_request
    def guard():
        g.user = None
        if session.get("uid"):
            with db.connect() as con:
                user = con.execute("SELECT * FROM users WHERE id=%s",
                                   (session["uid"],)).fetchone()
            if user and user["session_version"] == session.get("sv"):
                g.user = user
        if request.method in ("POST", "PUT", "DELETE"):
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
            if not hmac.compare_digest(sent.encode(), session.get("csrf", "-").encode()):
                abort(400, "Sessie verlopen, ververs de pagina.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob: data: https://images.igdb.com "
            "https://upload.wikimedia.org https://thumb.wikimedia.org; "
            "frame-ancestors 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/") and "/cover" not in request.path:
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def errors(e):
        return jsonify(error=e.description), e.code

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not g.user:
                if request.path.startswith("/api/"):
                    return jsonify(error="Niet ingelogd"), 401
                return redirect(url_for("login"))
            return view(*args, **kwargs)
        return wrapped

    def admin_required(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if not g.user["is_admin"]:
                abort(403)
            return view(*args, **kwargs)
        return wrapped

    def sign_in(user):
        session.clear()
        session.permanent = True
        session.update(uid=user["id"], sv=user["session_version"])
        return redirect(url_for("index"))

    def login_page(error=None):
        return render_template("login.html", error=error, csrf=csrf_token(),
                               google=google_login.enabled())

    @app.get("/auth/google")
    def google_start():
        if not google_login.enabled():
            abort(404)
        return google_login.start()

    @app.get("/auth/google/callback")
    def google_callback():
        if not google_login.enabled():
            abort(404)
        try:
            return sign_in(google_login.finish())
        except google_login.Refused as error:
            return login_page(str(error))

    @app.get("/sw.js")
    def service_worker():
        response = app.send_static_file("sw.js")
        response.headers["Cache-Control"] = "no-cache"
        return response

    # ---------- pagina's ----------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = None
        if request.method == "POST":
            name = request.form.get("username", "").strip()
            key = (request.remote_addr, name.lower())
            recent = [t for t in failures.get(key, []) if time.time() - t < 300]
            if len(recent) >= 8:
                error = "Te veel pogingen. Probeer het over 5 minuten opnieuw."
            else:
                with db.connect() as con:
                    user = con.execute("SELECT * FROM users WHERE lower(username)=lower(%s)",
                                       (name,)).fetchone()
                if user and check_password_hash(user["password_hash"],
                                                request.form.get("password", "")):
                    failures.pop(key, None)
                    return sign_in(user)
                failures[key] = recent + [time.time()]
                error = "Onjuiste gebruikersnaam of wachtwoord."
        return login_page(error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def index():
        with db.connect() as con:
            prefs = {name: preference(con, name) for name in PREFERENCES}
            parts = shown_parts(con)
        session.modified = True  # wie de app opent blijft weer 60 dagen ingelogd
        return render_template("index.html", user=g.user, csrf=csrf_token(),
                               features=excel.FEATURES,
                               kinds=hardware.KINDS, statuses=hardware.STATUSES,
                               item_kinds=lists.ITEM_KINDS,
                               parts=info.PARTS, shown_parts=parts,
                               google=google_login.enabled(), **prefs)

    def preference(con, name):
        row = con.execute("SELECT value FROM settings WHERE key=%s",
                          (f"{name}:{g.user['id']}",)).fetchone()
        return not row or row["value"] == "1"  # standaard aan

    def shown_parts(con):
        row = con.execute("SELECT value FROM settings WHERE key=%s",
                          (f"info:{g.user['id']}",)).fetchone()
        return info.DEFAULT_PARTS if not row else [p for p in row["value"].split(",") if p]

    @app.put("/api/preferences/info")
    @login_required
    def info_preferences():
        chosen = (request.get_json(silent=True) or {}).get("parts")
        if not isinstance(chosen, list):
            abort(400, "Ongeldige gegevens.")
        value = ",".join(key for key, _ in info.PARTS if key in chosen)
        with db.connect() as con:
            con.execute("INSERT INTO settings VALUES (%s,%s) ON CONFLICT (key) "
                        "DO UPDATE SET value=EXCLUDED.value", (f"info:{g.user['id']}", value))
        return jsonify(ok=True)

    @app.put("/api/preferences")
    @login_required
    def preferences():
        data = request.get_json(silent=True)
        if (not isinstance(data, dict) or not data or not set(data) <= set(PREFERENCES)
                or not all(isinstance(v, bool) for v in data.values())):
            abort(400, "Ongeldige gegevens.")
        with db.connect() as con:
            for name, value in data.items():
                con.execute("INSERT INTO settings VALUES (%s,%s) ON CONFLICT (key) "
                            "DO UPDATE SET value=EXCLUDED.value",
                            (f"{name}:{g.user['id']}", "1" if value else "0"))
        return jsonify(ok=True)

    # ---------- games ----------
    def game_json(row, role):
        for field in ("date_added", "date_completed", "date_loaned"):
            row[field] = row[field].isoformat() if row[field] else None
        floats(row)
        row.update(info.brief(row.pop("info", None), row))
        row["features"] = [f for f in row["features"].split(",") if f]
        row.pop("owner_id", None)
        row["own"], row["can_edit"] = role == "own", role != "read"
        if role == "read":  # meelezers zien niet waar iets ligt of wat je erbij schreef
            row.update(dict.fromkeys(PRIVATE))
        return row

    def read_payload():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        game = {f: excel.clean_text(f, data.get(f)) for f in excel.TEXT_FIELDS}
        game["players"] = excel.clean_players(data.get("players"))
        game["date_added"] = excel.clean_date(data.get("date_added"))
        game["date_completed"] = excel.clean_date(data.get("date_completed"))
        for field in excel.MONEY_FIELDS:
            game[field] = excel.clean_money(data.get(field))
        game["date_loaned"] = excel.loan_date(game["loaned_to"], data.get("date_loaned"))
        if not game["title"] or not game["platform"]:
            abort(400, "Titel en platform zijn verplicht.")
        game["rating"] = excel.clean_rating(data.get("rating"))
        game["playing"] = excel.clean_flag(data.get("playing"))
        chosen = data.get("features") or []
        game["features"] = ",".join(f for f in excel.FEATURES if f in chosen)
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
        select = ("SELECT games.*, covers.version AS cover, game_info.data AS info FROM games "
                  "LEFT JOIN covers ON covers.game_id = games.id "
                  "LEFT JOIN game_info ON game_info.game_id = games.id WHERE ")
        order = " ORDER BY lower(title), platform, games.id"
        if chosen == "all":
            rows = con.execute(select + "owner_id=%s" + order, (g.user["id"],)).fetchall()
            return [(r, "own") for r in rows]
        info = lists.target(con, chosen, "games", "read")
        rows = con.execute(
            select + "games.list_id=%s OR games.id IN "
            "(SELECT game_id FROM list_items WHERE list_id=%s AND game_id IS NOT NULL)" + order,
            (info["id"], info["id"])).fetchall()
        shares = {s["list_id"]: "edit" if s["can_edit"] else "read" for s in con.execute(
            "SELECT list_id, can_edit FROM list_shares WHERE user_id=%s",
            (g.user["id"],)).fetchall()}
        return [(r, "own" if r["owner_id"] == g.user["id"] else shares.get(r["list_id"], "read"))
                for r in rows]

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
            new_id = insert_game(con, game, lists.target(con, list_id, "games"))
        return jsonify(id=new_id), 201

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
        image = request.get_data()
        if not image.startswith(b"\xff\xd8\xff") or len(image) > 1_500_000:
            abort(400, "Alleen een JPEG tot 1,5 MB.")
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

    hardware.register(app, login_required)
    lists.register(app, login_required, insert_game)
    series.register(app, login_required)
    loans.register(app, login_required, game_access)
    info.register(app, login_required, game_access)

    @app.get("/api/info/status")
    @login_required
    def info_status():
        return jsonify(infojob.status(g.user["id"]))

    @app.post("/api/info/fetch")
    @login_required
    def info_fetch():
        require_igdb()
        infojob.start(g.user["id"])
        return jsonify(infojob.status(g.user["id"]))

    @app.post("/api/info/stop")
    @login_required
    def info_stop():
        infojob.stop(g.user["id"])
        return jsonify(ok=True)

    # ---------- streepjescode uit een foto ----------
    @app.post("/api/barcode")
    @login_required
    def barcode_read():
        return jsonify(code=barcode.read(request.get_data()))

    # ---------- game herkennen aan een foto van de voorkant ----------
    @app.post("/api/frontcover")
    @login_required
    def frontcover_read():
        words = frontcover.read_words(request.get_data())
        with db.connect() as con:
            games = con.execute("SELECT id, title, platform FROM games WHERE owner_id=%s",
                                (g.user["id"],)).fetchall()
        return jsonify(ids=[game["id"] for game in frontcover.rank(words, games)])

    # ---------- cover art via IGDB ----------
    def require_igdb():
        if not igdb.configured():
            abort(400, "Stel eerst IGDB_CLIENT_ID en IGDB_CLIENT_SECRET in bij de container.")

    @app.get("/api/covers/status")
    @login_required
    def cover_status():
        return jsonify(coverjob.status(g.user["id"]))

    @app.post("/api/covers/fetch")
    @login_required
    def cover_fetch():
        require_igdb()
        coverjob.start(g.user["id"])
        return jsonify(coverjob.status(g.user["id"]))

    @app.post("/api/covers/stop")
    @login_required
    def cover_stop():
        coverjob.stop(g.user["id"])
        return jsonify(ok=True)

    @app.get("/api/games/<int:game_id>/cover/search")
    @login_required
    def cover_search(game_id):
        require_igdb()
        with db.connect() as con:
            game_access(con, game_id)
            game = con.execute("SELECT title, platform FROM games WHERE id=%s",
                               (game_id,)).fetchone()
        term = request.args.get("q", "").strip()[:200] or game["title"]
        try:
            # Zonder resultaat op dit platform: zoek op alle platforms.
            results = igdb.search(term, game["platform"]) or igdb.search(term)
        except igdb.IgdbError as error:
            abort(400, str(error))
        return jsonify([{k: r[k] for k in ("name", "year", "image")} for r in results])

    @app.post("/api/games/<int:game_id>/cover/igdb")
    @login_required
    def cover_choose(game_id):
        require_igdb()
        data = request.get_json(silent=True) or {}
        with db.connect() as con:
            game_access(con, game_id)
        try:
            image = igdb.download(str(data.get("image") or ""))
        except igdb.IgdbError as error:
            abort(400, str(error))
        with db.connect() as con:
            game_access(con, game_id)
            coverjob.save(con, game_id, image, overwrite=True)
        return jsonify(ok=True)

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
            warnings=warnings[:20])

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
                       warnings=warnings[:20])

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
            extra = lambda wb: hardware_excel.add_sheet(wb, items)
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
        return jsonify(imported=added, updated=updated, deleted=deleted, warnings=warnings[:20])

    # ---------- accounts ----------
    def new_password(data, key="password"):
        password = str(data.get(key) or "")
        if len(password) < MIN_PASSWORD:
            abort(400, "Het wachtwoord moet minimaal 8 tekens zijn.")
        return password

    @app.put("/api/password")
    @login_required
    def change_password():
        data = request.get_json(silent=True) or {}
        if not check_password_hash(g.user["password_hash"], str(data.get("current") or "")):
            abort(400, "Huidig wachtwoord klopt niet.")
        hashed = generate_password_hash(new_password(data))
        with db.connect() as con:
            con.execute("UPDATE users SET password_hash=%s, session_version=session_version+1 "
                        "WHERE id=%s", (hashed, g.user["id"]))
        session["sv"] = g.user["session_version"] + 1
        return jsonify(ok=True)

    @app.get("/api/users")
    @admin_required
    def list_users():
        with db.connect() as con:
            return jsonify(con.execute(
                "SELECT id, username, is_admin, email, google_sub IS NOT NULL AS google "
                "FROM users ORDER BY lower(username)").fetchall())

    def clean_email(value):
        email = str(value or "").strip().lower()[:200]
        if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            abort(400, "Dit is geen e-mailadres.")
        return email or None

    def email_taken(con, email, user_id=0):
        return email and con.execute("SELECT 1 FROM users WHERE lower(email)=%s AND id<>%s",
                                     (email, user_id)).fetchone()

    @app.put("/api/users/<int:user_id>/email")
    @admin_required
    def set_email(user_id):
        email = clean_email((request.get_json(silent=True) or {}).get("email"))
        with db.connect() as con:
            if email_taken(con, email, user_id):
                abort(400, "Dit adres hoort al bij een andere gebruiker.")
            # Een ander adres betekent opnieuw koppelen.
            con.execute("UPDATE users SET google_sub=CASE WHEN lower(email) IS NOT DISTINCT FROM %s "
                        "THEN google_sub END, email=%s WHERE id=%s", (email, email, user_id))
        return jsonify(ok=True)

    @app.post("/api/users")
    @admin_required
    def add_user():
        data = request.get_json(silent=True) or {}
        name = str(data.get("username") or "").strip()[:50]
        if not name:
            abort(400, "Vul een gebruikersnaam in.")
        hashed = generate_password_hash(new_password(data))
        email = clean_email(data.get("email"))
        with db.connect() as con:
            if email_taken(con, email):
                abort(400, "Dit adres hoort al bij een andere gebruiker.")
            row = con.execute("INSERT INTO users (username, password_hash, email) VALUES (%s,%s,%s) "
                              "ON CONFLICT DO NOTHING RETURNING id", (name, hashed, email)).fetchone()
        if not row:
            abort(400, "Deze gebruikersnaam bestaat al.")
        return jsonify(row), 201

    @app.delete("/api/users/<int:user_id>")
    @admin_required
    def delete_user(user_id):
        if user_id == g.user["id"]:
            abort(400, "Je kunt jezelf niet verwijderen.")
        with db.connect() as con:
            con.execute("DELETE FROM users WHERE id=%s", (user_id,))
        return jsonify(ok=True)

    return app
