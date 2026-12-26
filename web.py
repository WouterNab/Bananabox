"""Wat alle onderdelen van de webapp delen."""
import secrets
from functools import wraps

from flask import abort, g, jsonify, redirect, request, session, url_for

import excel

SIGNUP_MODES = ("off", "approve", "open")  # zelf een account aanmaken


def signup_mode(con):
    row = con.execute("SELECT value FROM settings WHERE key='signup'").fetchone()
    return row["value"] if row and row["value"] in SIGNUP_MODES else "off"


def floats(row):
    for field in excel.MONEY_FIELDS:
        row[field] = None if row[field] is None else float(row[field])


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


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
