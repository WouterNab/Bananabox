"""Passkeys, met een nagemaakt toestel: goede aanmelding werkt, geknoei niet."""
import hashlib
import json
import os

os.environ["PUBLIC_URL"] = "https://voorbeeld.test"

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from werkzeug.security import generate_password_hash

import app
import db
import passkeys
from passkeys import encode

web = app.create_app()
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username='sleutel'")
    user = con.execute("INSERT INTO users (username, password_hash) VALUES ('sleutel', %s) RETURNING *",
                       (generate_password_hash("wachtwoord123"),)).fetchone()

KEY, CREDENTIAL = ec.generate_private_key(ec.SECP256R1()), os.urandom(20)


def device(kind, challenge, origin="https://voorbeeld.test", domain="voorbeeld.test",
           flags=0x05, count=0, key=KEY):
    """Wat browser en toestel samen terugsturen."""
    client = json.dumps({"type": kind, "challenge": challenge, "origin": origin}).encode()
    auth = hashlib.sha256(domain.encode()).digest()
    create = kind == "webauthn.create"
    auth += bytes([flags | (0x40 if create else 0)]) + count.to_bytes(4, "big")
    if create:
        auth += bytes(16) + len(CREDENTIAL).to_bytes(2, "big") + CREDENTIAL
    data = {"id": encode(CREDENTIAL), "clientDataJSON": encode(client), "authenticatorData": encode(auth)}
    if create:
        data.update(algorithm=-7, publicKey=encode(key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)))
    else:
        data["signature"] = encode(key.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256())))
    return data


me, H = web.test_client(), {"X-CSRF-Token": "c"}
with me.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")

# Toevoegen vraagt het wachtwoord.
assert me.post("/api/passkeys/options", json={"password": "fout"}, headers=H).status_code == 400
options = me.post("/api/passkeys/options", json={"password": "wachtwoord123"}, headers=H).get_json()
assert options["rp"]["id"] == "voorbeeld.test"
reply = me.post("/api/passkeys", json=device("webauthn.create", options["challenge"]), headers=H)
assert reply.status_code == 201, reply.data
assert len(me.get("/api/passkeys").get_json()) == 1


def visitor():
    browser = web.test_client()
    page = browser.get("/login").get_data(as_text=True)
    assert "Inloggen met passkey" in page
    with browser.session_transaction() as session:
        return browser, {"X-CSRF-Token": session["csrf"]}


def attempt(**tampered):
    browser, headers = visitor()
    challenge = browser.post("/passkey/options", json={}, headers=headers).get_json()["challenge"]
    data = device("webauthn.get", challenge, **tampered)
    reply = browser.post("/passkey/login", json=data, headers=headers)
    return browser, headers, data, reply


for bad in ({"origin": "https://nep.voorbeeld.test"}, {"domain": "nep.test"}, {"flags": 0x01},
            {"key": ec.generate_private_key(ec.SECP256R1())}):
    browser, _, _, reply = attempt(**bad)
    assert reply.status_code == 400 and browser.get("/api/games").status_code == 401, bad

browser, headers, data, reply = attempt(count=5)
assert reply.status_code == 200, reply.data
assert browser.get("/api/games").status_code == 200

# Hetzelfde antwoord nog eens, ook door iemand anders, werkt niet.
other, other_headers = visitor()
assert other.post("/passkey/login", json=data, headers=other_headers).status_code == 400
# Een teller die niet oploopt wijst op een kopie.
assert attempt(count=5)[3].status_code == 400
# Zonder CSRF-kenmerk gebeurt er niets.
assert web.test_client().post("/passkey/options", json={}).status_code == 400

# Vlak na het inloggen mag het zonder wachtwoord (het aanbod), daarna niet meer.
assert 'id="passkeyoffer"' in browser.get("/").get_data(as_text=True)
assert browser.post("/api/passkeys/options", json={"password": ""}, headers=None).status_code == 400
with browser.session_transaction() as session:
    fresh = {"X-CSRF-Token": session["csrf"]}
assert browser.post("/api/passkeys/options", json={"password": ""}, headers=fresh).status_code == 200
assert browser.post("/api/passkeys/options", json={"password": "fout"}, headers=fresh).status_code == 400
with browser.session_transaction() as session:
    session["since"] -= 3600
assert browser.post("/api/passkeys/options", json={"password": ""}, headers=fresh).status_code == 400
assert 'id="passkeyoffer"' not in browser.get("/").get_data(as_text=True)

# Een ander kan jouw passkey niet verwijderen; jij wel, en daarna werkt hij niet meer.
with db.connect() as con:
    admin = con.execute("SELECT * FROM users WHERE is_admin LIMIT 1").fetchone()
boss = web.test_client()
with boss.session_transaction() as session:
    session.update(uid=admin["id"], sv=admin["session_version"], csrf="c")
assert boss.delete("/api/passkeys/" + encode(CREDENTIAL), headers=H).status_code == 404
assert me.delete("/api/passkeys/" + encode(CREDENTIAL), headers=H).status_code == 200
assert attempt(count=9)[3].status_code == 400

# Zonder https-adres staan passkeys uit.
os.environ["PUBLIC_URL"] = "http://192.168.1.10"
assert passkeys.site() is None and me.post("/api/passkeys/options", json={}, headers=H).status_code == 404

with db.connect() as con:
    con.execute("DELETE FROM users WHERE username='sleutel'")
print("passkeys: geslaagd")
