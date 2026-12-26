"""Inloggen met Google (OpenID Connect)."""
import base64
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from flask import redirect, request, session

import db

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")


UNKNOWN = ("Dit Google-account hoort niet bij een gebruiker. "
           "Vraag de beheerder om je adres toe te voegen.")


class Refused(Exception):
    """Met een melding die de gebruiker mag zien."""


def setting(name):
    return os.environ.get(name, "").strip()


def enabled():
    return all(setting(n) for n in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "PUBLIC_URL"))


def redirect_uri():
    return setting("PUBLIC_URL").rstrip("/") + "/auth/google/callback"


def start():
    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    session["google"] = {"state": state, "nonce": nonce}
    return redirect(AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": setting("GOOGLE_CLIENT_ID"), "redirect_uri": redirect_uri(),
        "response_type": "code", "scope": "openid email", "state": state, "nonce": nonce,
        "prompt": "select_account"}))


def _token(code):
    body = urllib.parse.urlencode({
        "code": code, "client_id": setting("GOOGLE_CLIENT_ID"),
        "client_secret": setting("GOOGLE_CLIENT_SECRET"), "redirect_uri": redirect_uri(),
        "grant_type": "authorization_code"}).encode()
    with urllib.request.urlopen(urllib.request.Request(TOKEN_URL, body), timeout=15) as reply:
        return json.load(reply)["id_token"]


def _claims(token):
    # Het token komt rechtstreeks via https van Google, niet via de browser;
    # daarom volstaat het controleren van de inhoud.
    payload = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def finish():
    """Geeft (gebruiker, None), of (None, gegevens) als dit Google-account nog onbekend is."""
    expected = session.pop("google", None)
    state = request.args.get("state", "")
    if not expected or not hmac.compare_digest(state.encode(), expected["state"].encode()):
        raise Refused("Het inloggen is verlopen. Probeer het opnieuw.")
    if not request.args.get("code"):
        raise Refused("Inloggen met Google is afgebroken.")
    try:
        claims = _claims(_token(request.args["code"]))
    except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError):
        raise Refused("Google kon de aanmelding niet bevestigen. Controleer de instellingen.") from None
    if (claims.get("iss") not in ISSUERS or claims.get("aud") != setting("GOOGLE_CLIENT_ID")
            or claims.get("exp", 0) < time.time() or claims.get("nonce") != expected["nonce"]
            or not claims.get("sub")):
        raise Refused("Google kon de aanmelding niet bevestigen.")
    email = str(claims.get("email") or "").lower()
    # Alleen bij Gmail en Google Workspace staat Google zelf in voor het adres.
    trusted = claims.get("email_verified") is True and (
        email.endswith(("@gmail.com", "@googlemail.com")) or claims.get("hd"))
    with db.connect() as con:
        user = con.execute("SELECT * FROM users WHERE google_sub=%s", (claims["sub"],)).fetchone()
        if not user and trusted:
            # De eerste keer op e-mailadres; daarna geldt alleen nog het vaste Google-nummer.
            user = con.execute(
                "UPDATE users SET google_sub=%s WHERE lower(email)=%s AND google_sub IS NULL "
                "RETURNING *", (claims["sub"], email)).fetchone()
        if user:
            return user, None
        taken = con.execute("SELECT 1 FROM users WHERE lower(email)=%s", (email,)).fetchone()
    # Een bestaand account nemen we nooit over, en zonder bevestigd adres maken we niets aan.
    if taken or not email or claims.get("email_verified") is not True:
        raise Refused(UNKNOWN)
    return None, {"sub": claims["sub"], "email": email}
