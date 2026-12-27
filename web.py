"""Wat alle onderdelen van de webapp delen."""
import secrets
import time
from functools import wraps

from flask import abort, g, jsonify, redirect, request, session, url_for

import excel
import i18n

SIGNUP_MODES = ("off", "approve", "open")  # zelf een account aanmaken
FRESH_SECONDS = 15 * 60


def signup_mode(con):
    row = con.execute("SELECT value FROM settings WHERE key='signup'").fetchone()
    return row["value"] if row and row["value"] in SIGNUP_MODES else "off"


def already_done(con):
    """Onthoudt het kenmerk van een nieuwe toevoeging; True als die al eens is aangekomen.

    Hoort in dezelfde transactie als de toevoeging zelf.
    """
    key = request.headers.get("X-Change-Id", "")[:64]
    if not key:
        return False
    return not con.execute("INSERT INTO sync_done (user_id, key) VALUES (%s,%s) "
                           "ON CONFLICT DO NOTHING RETURNING key", (g.user["id"], key)).fetchone()


def floats(row):
    for field in excel.MONEY_FIELDS:
        row[field] = None if row[field] is None else float(row[field])


def start_session(user):
    """Een verse sessie voor wie net heeft bewezen wie hij is."""
    session.clear()
    session.permanent = True
    session.update(uid=user["id"], sv=user["session_version"], since=int(time.time()))


def just_signed_in():
    return time.time() - session.get("since", 0) < FRESH_SECONDS


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user:
            if request.path.startswith("/api/"):
                return jsonify(error=i18n.t("Niet ingelogd")), 401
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
