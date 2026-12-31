"""Inloggen, uitloggen en het beheer van accounts."""
import ipaddress
import re
import time

from flask import abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
import i18n
import google_login
import passkeys
from web import SIGNUP_MODES, admin_required, csrf_token, login_required, signup_mode, start_session

MIN_PASSWORD = 8
NO_PASSWORD = "!"  # account dat alleen met Google inlogt; geen wachtwoord past hierop
WAITING = "Je account wacht nog op goedkeuring van de beheerder."
TRIES_PER_NAME, TRIES_PER_ADDRESS = 8, 30  # per 5 minuten
# Zonder "@": een zelfgekozen naam mag nooit op het e-mailadres van een ander lijken.
NAME_RULE = "Kies 3 tot 30 tekens: letters, cijfers, spatie, punt of streepje."


def clean_name(value):
    """De opgeschoonde naam en of die mag."""
    name = " ".join(str(value or "").split())
    return name, bool(re.fullmatch(r"[\w .-]{3,30}", name))


def client_address():
    """Het adres van de bezoeker, ook achter een reverse proxy.

    Alleen als de verbinding van het eigen netwerk komt telt het laatste adres uit
    X-Forwarded-For: dat heeft de proxy er zelf achter gezet. Iemand van buiten kan
    dus niet zelf een ander adres opgeven.
    """
    peer = request.remote_addr or ""
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[-1].strip()
    try:
        if forwarded and ipaddress.ip_address(peer).is_private:
            return str(ipaddress.ip_address(forwarded))
    except ValueError:
        pass
    return peer


def register(app):
    failures = {}  # (ip, naam) of ip -> tijdstippen; per proces (1 gunicorn-worker)

    def sign_in(user):
        start_session(user)
        return redirect(url_for("index"))

    def login_page(error=None, message=None):
        with db.connect() as con:
            signup = google_login.enabled() and signup_mode(con) != "off"
        return render_template("login.html", error=i18n.message(error), message=i18n.message(message), csrf=csrf_token(),
                               google=google_login.enabled(), signup=signup,
                               passkeys=bool(passkeys.site()))

    def signup_page(email, name, error=None):
        return render_template("signup.html", email=email, name=name, error=i18n.message(error), csrf=csrf_token())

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
            user, new = google_login.finish()
        except google_login.Refused as error:
            return login_page(str(error))
        if user:
            return sign_in(user) if user["approved"] else login_page(message=WAITING)
        with db.connect() as con:
            if signup_mode(con) == "off":
                return login_page(google_login.UNKNOWN)
        session["signup"] = {**new, "at": time.time()}
        suggestion = re.sub(r"[^\w .-]", "", new["email"].split("@")[0])[:30]
        return signup_page(new["email"], suggestion)

    @app.post("/auth/signup")
    def google_signup():
        new = session.get("signup")
        if not google_login.enabled() or not new or time.time() - new["at"] > 600:
            return login_page("Het aanmelden is verlopen. Kies opnieuw Inloggen met Google.")
        name, allowed = clean_name(request.form.get("username"))
        if not allowed:
            return signup_page(new["email"], name, NAME_RULE)
        with db.connect() as con:
            mode = signup_mode(con)
            if mode == "off":
                return login_page("Aanmelden staat uit.")
            user = con.execute(
                "INSERT INTO users (username, password_hash, email, google_sub, approved) "
                "VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *",
                (name, NO_PASSWORD, new["email"], new["sub"], mode == "open")).fetchone()
        if not user:
            return signup_page(new["email"], name, "Deze gebruikersnaam bestaat al.")
        session.pop("signup")
        return sign_in(user) if user["approved"] else login_page(
            message="Je aanvraag is verstuurd. Zodra de beheerder hem goedkeurt, kun je inloggen.")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = None
        if request.method == "POST":
            name = request.form.get("username", "").strip()
            address = client_address()
            key = (address, name.lower())
            now = time.time()
            recent = [t for t in failures.get(key, []) if now - t < 300]
            # Ook per adres, tegen steeds een andere naam proberen.
            anywhere = [t for t in failures.get(address, []) if now - t < 300]
            if len(recent) >= TRIES_PER_NAME or len(anywhere) >= TRIES_PER_ADDRESS:
                error = "Te veel pogingen. Probeer het over 5 minuten opnieuw."
            else:
                with db.connect() as con:
                    user = con.execute("SELECT * FROM users WHERE lower(username)=lower(%s)",
                                       (name,)).fetchone()
                if user and check_password_hash(user["password_hash"],
                                                request.form.get("password", "")):
                    failures.pop(key, None)
                    return sign_in(user)
                if len(failures) > 1000:  # verzonnen namen mogen het geheugen niet vullen
                    for old in [k for k, v in failures.items() if now - v[-1] > 300]:
                        del failures[old]
                failures[key] = recent + [now]
                failures[address] = anywhere + [now]
                error = "Onjuiste gebruikersnaam of wachtwoord."
        return login_page(error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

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

    @app.put("/api/account/username")
    @login_required
    def change_username():
        name, allowed = clean_name((request.get_json(silent=True) or {}).get("username"))
        if not allowed:
            abort(400, NAME_RULE)
        with db.connect() as con:
            row = con.execute(
                "UPDATE users SET username=%s WHERE id=%s AND NOT EXISTS "
                "(SELECT 1 FROM users WHERE lower(username)=lower(%s) AND id<>%s) RETURNING username",
                (name, g.user["id"], name, g.user["id"])).fetchone()
        if not row:
            abort(400, "Deze gebruikersnaam bestaat al.")
        return jsonify(username=row["username"])

    @app.get("/api/users")
    @admin_required
    def list_users():
        with db.connect() as con:
            return jsonify(con.execute(
                "SELECT id, username, is_admin, email, google_sub IS NOT NULL AS google, approved "
                "FROM users ORDER BY approved, lower(username)").fetchall())

    @app.get("/api/stats")
    @admin_required
    def statistics():
        """Alleen aantallen over de hele installatie: geen namen, titels of bedragen."""
        with db.connect() as con:
            return jsonify(con.execute(
                "SELECT (SELECT count(*) FROM users WHERE approved) AS users, "
                "(SELECT count(*) FROM users WHERE NOT approved) AS waiting, "
                "(SELECT count(*) FROM lists) AS lists, "
                "(SELECT count(*) FROM lists WHERE kind='games') AS game_lists, "
                "(SELECT count(*) FROM lists WHERE kind='hardware') AS hardware_lists, "
                "(SELECT count(*) FROM lists WHERE kind='wishlist') AS wishlists, "
                "(SELECT count(DISTINCT list_id) FROM list_shares) AS shared, "
                "(SELECT count(*) FROM games) AS games, "
                "(SELECT coalesce(sum(quantity), 0) FROM hardware) AS hardware, "
                "(SELECT count(*) FROM list_items i JOIN lists l ON l.id=i.list_id "
                "WHERE l.kind='wishlist') AS wishes").fetchone())

    @app.post("/api/users/<int:user_id>/approve")
    @admin_required
    def approve_user(user_id):
        with db.connect() as con:
            con.execute("UPDATE users SET approved=TRUE WHERE id=%s", (user_id,))
        return jsonify(ok=True)

    @app.put("/api/settings/signup")
    @admin_required
    def set_signup():
        mode = (request.get_json(silent=True) or {}).get("mode")
        if mode not in SIGNUP_MODES:
            abort(400, "Ongeldige keuze.")
        with db.connect() as con:
            con.execute("INSERT INTO settings VALUES ('signup',%s) ON CONFLICT (key) "
                        "DO UPDATE SET value=EXCLUDED.value", (mode,))
        return jsonify(ok=True)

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
