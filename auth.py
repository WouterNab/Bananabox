"""Inloggen, uitloggen en het beheer van accounts."""
import re
import time

from flask import abort, g, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
import google_login
from web import admin_required, csrf_token, login_required

MIN_PASSWORD = 8

def register(app):
    failures = {}  # (ip, naam) -> tijdstippen; per proces (1 gunicorn-worker)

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
