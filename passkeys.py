"""Inloggen met een passkey (WebAuthn): Face ID, vingerafdruk of de pincode van het toestel.

Het toestel bewaart de geheime sleutel; hier staat alleen de openbare. De browser levert die
al in een leesbaar formaat aan (getPublicKey), dus we hoeven zelf niets te ontleden.
"""
import base64
import hashlib
import json
import os
import secrets
import time
import urllib.parse

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from flask import abort, g, jsonify, request, session
from werkzeug.security import check_password_hash

import db
from web import just_signed_in, login_required, start_session

ES256, RS256 = -7, -257
PRESENT, VERIFIED, ATTESTED = 0x01, 0x04, 0x40  # vlaggen van het toestel
MAX_PER_USER = 10


def site():
    """(domeinnaam, adres) uit PUBLIC_URL, of None als passkeys niet kunnen."""
    url = urllib.parse.urlsplit(os.environ.get("PUBLIC_URL", "").strip())
    if not url.hostname or (url.scheme != "https" and url.hostname != "localhost"):
        return None
    return url.hostname, f"{url.scheme}://{url.netloc}".lower()


def encode(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def decode(value):
    if not isinstance(value, str) or len(value) > 4000:
        raise ValueError("ongeldig")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def load_key(der, algorithm):
    key = serialization.load_der_public_key(der)
    if algorithm == ES256 and isinstance(key, ec.EllipticCurvePublicKey) and key.curve.name == "secp256r1":
        return key
    if algorithm == RS256 and isinstance(key, rsa.RSAPublicKey) and key.key_size >= 2048:
        return key
    raise ValueError("onbekend soort sleutel")


def check(data, kind, challenge):
    """Controleert wat browser en toestel hebben ondertekend; geeft (clientData, authData)."""
    domain, origin = site()
    client_raw, auth = decode(data.get("clientDataJSON")), decode(data.get("authenticatorData"))
    client = json.loads(client_raw)
    if (client.get("type") != kind or client.get("challenge") != challenge
            or str(client.get("origin", "")).lower() != origin):
        raise ValueError("verkeerde pagina of verlopen")
    if len(auth) < 37 or auth[:32] != hashlib.sha256(domain.encode()).digest():
        raise ValueError("verkeerd domein")
    if not auth[32] & PRESENT or not auth[32] & VERIFIED:
        raise ValueError("niet bevestigd op het toestel")
    return client_raw, auth


def register(app):
    # Per proces (1 gunicorn-worker). Hier bewaard, niet in de cookie: zo geldt elke vraag één keer.
    challenges = {}  # challenge -> (soort, sessie, tijdstip)

    def ask(purpose):
        now = time.time()
        for old in [c for c, v in challenges.items() if now - v[2] > 300]:
            del challenges[old]
        while len(challenges) >= 1000:
            del challenges[next(iter(challenges))]
        challenge = encode(secrets.token_bytes(32))
        challenges[challenge] = (purpose, session.get("csrf"), now)
        return challenge

    def answered(data, purpose):
        """De challenge uit het antwoord, als die van deze sessie is en nog niet gebruikt."""
        challenge = json.loads(decode(data.get("clientDataJSON"))).get("challenge")
        found = challenges.pop(challenge, None) if isinstance(challenge, str) else None
        if not found or found[:2] != (purpose, session.get("csrf")) or time.time() - found[2] > 300:
            raise ValueError("verlopen")
        return challenge

    def body():
        data = request.get_json(silent=True)
        if not site():
            abort(404, "Passkeys staan uit: vul PUBLIC_URL (https) in bij de container.")
        if not isinstance(data, dict):
            abort(400, "Ongeldige gegevens.")
        return data

    # ---------- beheren ----------
    @app.get("/api/passkeys")
    @login_required
    def list_passkeys():
        with db.connect() as con:
            return jsonify(con.execute(
                "SELECT id, name, created::date::text AS created, last_used::date::text AS last_used "
                "FROM passkeys WHERE user_id=%s ORDER BY passkeys.created, id", (g.user["id"],)).fetchall())

    @app.post("/api/passkeys/options")
    @login_required
    def register_options():
        data = body()
        # Een openstaande sessie alleen mag niet genoeg zijn om een blijvende sleutel toe te voegen.
        # Wie net is ingelogd (het aanbod daarna) hoeft niet nog eens.
        password = str(data.get("password") or "")
        if g.user["password_hash"] != "!" and (password or not just_signed_in()) and not check_password_hash(
                g.user["password_hash"], password):
            abort(400, "Je wachtwoord klopt niet.")
        with db.connect() as con:
            known = con.execute("SELECT id FROM passkeys WHERE user_id=%s", (g.user["id"],)).fetchall()
        if len(known) >= MAX_PER_USER:
            abort(400, "Verwijder eerst een oude passkey.")
        return jsonify(
            challenge=ask(f"new:{g.user['id']}"),
            rp={"id": site()[0], "name": "Bananabox"},
            user={"id": encode(str(g.user["id"]).encode()), "name": g.user["username"],
                  "displayName": g.user["username"]},
            exclude=[row["id"] for row in known])

    @app.post("/api/passkeys")
    @login_required
    def add_passkey():
        data = body()
        try:
            challenge = answered(data, f"new:{g.user['id']}")
            _, auth = check(data, "webauthn.create", challenge)
            credential = decode(data.get("id"))
            length = int.from_bytes(auth[53:55], "big")
            if not auth[32] & ATTESTED or not credential or auth[55:55 + length] != credential:
                raise ValueError("onbekende sleutel")
            algorithm, der = data.get("algorithm"), decode(data.get("publicKey"))
            load_key(der, algorithm)
        except (ValueError, TypeError, AttributeError):
            abort(400, "De passkey kon niet worden toegevoegd. Probeer het opnieuw.")
        name = str(data.get("name") or "").strip()[:60] or "Toestel"
        with db.connect() as con:
            added = con.execute(
                "INSERT INTO passkeys (id, user_id, public_key, algorithm, sign_count, name) "
                "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING id",
                (encode(credential), g.user["id"], der, algorithm,
                 int.from_bytes(auth[33:37], "big"), name)).fetchone()
        if not added:
            abort(400, "Deze passkey is al geregistreerd.")
        return jsonify(ok=True), 201

    @app.delete("/api/passkeys/<key_id>")
    @login_required
    def delete_passkey(key_id):
        with db.connect() as con:
            if not con.execute("DELETE FROM passkeys WHERE id=%s AND user_id=%s RETURNING id",
                               (key_id, g.user["id"])).fetchone():
                abort(404, "Niet gevonden.")
        return jsonify(ok=True)

    # ---------- inloggen ----------
    @app.post("/passkey/options")
    def login_options():
        body()
        return jsonify(challenge=ask("login"), rpId=site()[0])

    @app.post("/passkey/login")
    def login_passkey():
        data = body()
        failed = "Inloggen met deze passkey lukte niet."
        try:
            challenge = answered(data, "login")
            client, auth = check(data, "webauthn.get", challenge)
            key_id = encode(decode(data.get("id")))
            signature = decode(data.get("signature"))
        except (ValueError, TypeError, AttributeError):
            abort(400, failed)
        with db.connect() as con:
            row = con.execute("SELECT * FROM passkeys WHERE id=%s FOR UPDATE", (key_id,)).fetchone()
            if not row:
                abort(400, failed)
            signed = auth + hashlib.sha256(client).digest()
            key = load_key(bytes(row["public_key"]), row["algorithm"])
            try:
                if row["algorithm"] == ES256:
                    key.verify(signature, signed, ec.ECDSA(hashes.SHA256()))
                else:
                    key.verify(signature, signed, padding.PKCS1v15(), hashes.SHA256())
            except InvalidSignature:
                abort(400, failed)
            count = int.from_bytes(auth[33:37], "big")
            if row["sign_count"] and count <= row["sign_count"]:  # teller terug: mogelijk een kopie
                abort(400, failed)
            user = con.execute("SELECT * FROM users WHERE id=%s", (row["user_id"],)).fetchone()
            if not user["approved"]:
                abort(400, "Je account wacht nog op goedkeuring van de beheerder.")
            con.execute("UPDATE passkeys SET sign_count=%s, last_used=now() WHERE id=%s",
                        (count, key_id))
        start_session(user)
        return jsonify(ok=True)
