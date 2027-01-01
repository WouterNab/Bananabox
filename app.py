"""Bananabox: game database. Zet de webapp in elkaar; de onderdelen staan in eigen bestanden."""
import hashlib
import hmac
import os
import secrets
from datetime import timedelta

from flask import Flask, abort, g, jsonify, render_template, request, session
from werkzeug.security import generate_password_hash

import about
import auth
import backup
import compress
import db
import ebay
import excel
import games
import google_login
import hardware
import i18n
import info
import lists
import loans
import media
import overview
import passkeys
import prices
import series
import share
import transfer
import wish
from web import csrf_token, just_signed_in, login_required, signup_mode

PREFERENCES = ("covers", "barcodes", "prices")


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
            if len(password) < auth.MIN_PASSWORD:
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

    @app.before_request
    def guard():
        g.user = None
        if session.get("uid"):
            with db.connect() as con:
                user = con.execute("SELECT * FROM users WHERE id=%s",
                                   (session["uid"],)).fetchone()
            if user and user["approved"] and user["session_version"] == session.get("sv"):
                g.user = user
        g.lang = (g.user and g.user["lang"]) or i18n.browser_language()
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            sent = request.headers.get("X-CSRF-Token") or request.form.get("csrf", "")
            if not hmac.compare_digest(sent.encode(), session.get("csrf", "-").encode()):
                if request.headers.get("X-Change-Id"):  # de wachtrij probeert het later opnieuw
                    return jsonify(error=i18n.t("Sessie verlopen, ververs de pagina."), expired=True), 400
                abort(400, "Sessie verlopen, ververs de pagina.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob: data: https://images.igdb.com "
            "https://upload.wikimedia.org https://thumb.wikimedia.org; "
            "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")
        if app.config["SESSION_COOKIE_SECURE"]:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if request.path.startswith("/api/") and "/cover" not in request.path:
            response.headers["Cache-Control"] = "no-store"
        if request.path.startswith("/delen/"):  # gedeelde link: niets bewaren of doorgeven
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def errors(e):
        return jsonify(error=i18n.message(e.description)), e.code

    @app.get("/sw.js")
    def service_worker():
        response = app.send_static_file("sw.js")
        response.headers["Cache-Control"] = "no-cache"
        return response

    # ---------- pagina's ----------
    @app.get("/")
    @login_required
    def index():
        with db.connect() as con:
            prefs = {name: preference(con, name) for name in PREFERENCES}
            parts = shown_parts(con)
            signup = signup_mode(con)
            waiting = con.execute("SELECT count(*) AS n FROM users WHERE NOT approved").fetchone()["n"]
        session.modified = True  # wie de app opent blijft weer 60 dagen ingelogd
        return render_template("index.html", user=g.user, csrf=csrf_token(),
                               features=excel.FEATURES,
                               kinds=hardware.KINDS, statuses=hardware.STATUSES,
                               item_kinds=lists.ITEM_KINDS,
                               parts=info.PARTS, shown_parts=parts,
                               google=google_login.enabled(), signup=signup,
                               passkeys=bool(passkeys.site()), fresh=just_signed_in(),
                               waiting=waiting if g.user["is_admin"] else 0,
                               has_password=g.user["password_hash"] != auth.NO_PASSWORD, **prefs)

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

    app.jinja_env.globals["_"] = i18n.t

    @app.context_processor
    def language():
        lang = i18n.language()
        template = "Bananabox_template.xlsx" if lang == "en" else "Bananabox_sjabloon.xlsx"
        return {"lang": lang, "dictionary": i18n.dictionary(lang), "template_file": template}

    @app.put("/api/preferences/language")
    @login_required
    def language_preference():
        chosen = (request.get_json(silent=True) or {}).get("lang")
        if chosen not in i18n.LANGUAGES:
            abort(400, "Ongeldige keuze.")
        with db.connect() as con:
            con.execute("UPDATE users SET lang=%s WHERE id=%s", (chosen, g.user["id"]))
        return jsonify(ok=True)

    auth.register(app)
    passkeys.register(app)
    games.register(app)
    media.register(app)
    transfer.register(app)
    hardware.register(app, login_required)
    lists.register(app, login_required, games.insert_game)
    wish.register(app, login_required)
    about.register(app, login_required)
    backup.register(app)
    share.register(app)
    ebay.register(app)
    prices.register(app)
    series.register(app, login_required)
    loans.register(app, login_required, games.game_access)
    info.register(app, login_required, games.game_access)
    overview.register(app)
    compress.register(app)
    return app
