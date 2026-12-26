"""Test Google-login, hardware in Excel, wishlist met streepjescode en de service worker."""
import base64
import gzip
import io
import json
import os
import time
import urllib.parse

os.environ.update(GOOGLE_CLIENT_ID="test-id", GOOGLE_CLIENT_SECRET="test-secret",
                  PUBLIC_URL="https://voorbeeld.test/")

import openpyxl

import app
import db
import google_login

web = app.create_app()
client = web.test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    con.execute("DELETE FROM users WHERE NOT is_admin")
    con.execute("UPDATE users SET email=NULL, google_sub=NULL")
    admin = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=admin["id"], sv=admin["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


# ---------- Google ----------
def google(claims=None, state=None):
    """Doorloopt de login in een nieuwe browser, met nagebootst antwoord van Google."""
    browser = web.test_client()
    reply = browser.get("/auth/google")
    assert reply.status_code == 302 and reply.location.startswith(google_login.AUTH_URL), reply.location
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(reply.location).query))
    assert query["redirect_uri"] == "https://voorbeeld.test/auth/google/callback", query
    body = {"iss": "https://accounts.google.com", "aud": "test-id", "exp": time.time() + 60,
            "nonce": query["nonce"], "sub": "123", "email": "Speler@gmail.com",
            "email_verified": True} | (claims or {})
    encoded = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    google_login._token = lambda code: f"kop.{encoded}.handtekening"
    reply = browser.get("/auth/google/callback", query_string={"code": "x", "state": state or query["state"]})
    return reply.status_code == 302 and browser.get("/api/games").status_code == 200


assert not google()  # nog niemand met dit adres
assert client.put(f"/api/users/{admin['id']}/email", json={"email": "geen adres"}, headers=H).status_code == 400
assert client.put(f"/api/users/{admin['id']}/email", json={"email": "speler@gmail.com"},
                  headers=H).status_code == 200
assert client.post("/api/users", json={"username": "twee", "password": "wachtwoord12",
                                       "email": "SPELER@gmail.com"}, headers=H).status_code == 400
for wrong in ({"aud": "ander"}, {"iss": "https://nep.test"}, {"exp": 1}, {"nonce": "x"},
              {"email_verified": False}):
    assert not google(wrong), wrong
assert not google(state="verzonnen")
assert google()
assert google({"email": "nieuw@gmail.com"})  # daarna telt het vaste Google-nummer
assert not google({"sub": "999"})  # een ander account met hetzelfde adres komt er niet meer in
# Adres aanpassen koppelt opnieuw; een adres buiten Gmail of Workspace wordt niet vertrouwd.
client.put(f"/api/users/{admin['id']}/email", json={"email": "ik@eigen.test"}, headers=H)
assert not google() and not google({"email": "ik@eigen.test"})
assert google({"email": "ik@eigen.test", "hd": "eigen.test"})
assert "Inloggen met Google" in web.test_client().get("/login").get_data(as_text=True)

# Na een mislukte Google-poging moet inloggen met wachtwoord op die pagina gewoon werken.
page = web.test_client().get("/auth/google/callback?state=x&code=x").get_data(as_text=True)
assert 'action="/login"' in page

# ---------- hardware in Excel ----------
console = {"kind": "Console", "platform": "PS2", "name": "PlayStation 2", "color": "Zwart",
           "quantity": 1, "status": "Werkt", "value": "60"}
parent = client.post("/api/hardware", json=console, headers=H).get_json()["id"]
client.post("/api/hardware", json=console | {"kind": "Controller", "name": "=DualShock 2",
                                             "quantity": 2, "parent_id": parent}, headers=H)


def hardware():
    return client.get("/api/hardware").get_json()


def export():
    return client.get("/api/export?hardware=1").data


def upload(data, **extra):
    reply = client.post("/api/hardware/import", headers=H,
                        data={"file": (io.BytesIO(data), "a.xlsx"), **extra})
    assert reply.status_code == 200, reply.get_data()
    return reply.get_json()


before, file = hardware(), export()
assert "Hardware" not in openpyxl.load_workbook(io.BytesIO(client.get("/api/export").data)).sheetnames
assert upload(file)["imported"] == 0 and hardware() == before, hardware()

# Alles kwijt en terugzetten: de koppeling blijft.
for item in before:
    client.delete(f"/api/hardware/{item['id']}", headers=H)
assert upload(file)["imported"] == 2
now = {h["kind"]: h for h in hardware()}
assert now["Controller"]["parent_id"] == now["Console"]["id"] and now["Controller"]["quantity"] == 2
assert now["Controller"]["name"] == "=DualShock 2" and now["Console"]["value"] == 60

# Aanpassen in Excel, iets toevoegen, en iets weglaten.
wb = openpyxl.load_workbook(io.BytesIO(export()))
ws = wb["Hardware"]
head = [c.value for c in ws[1]]
for row in ws.iter_rows(min_row=2):
    if row[head.index("Kind")].value == "Controller":
        ws.delete_rows(row[0].row)
        break
ws.cell(2, head.index("Color") + 1, "Zilver")
ws.append([None, "kabel of voeding", "PS2", "Voedingskabel"])
out = io.BytesIO()
wb.save(out)
result = upload(out.getvalue())
assert (result["imported"], result["updated"], result["deleted"]) == (1, 1, 0), result
assert len(hardware()) == 3
result = upload(out.getvalue(), exact="1")
assert result["deleted"] == 1 and sorted(h["kind"] for h in hardware()) == ["Console", "Kabel of voeding"]
assert next(h for h in hardware() if h["kind"] == "Console")["color"] == "Zilver"

# ---------- wishlist met streepjescode ----------
lists = client.get("/api/lists").get_json()["lists"]
wish = next(l["id"] for l in lists if l["kind"] == "wishlist")
client.post(f"/api/lists/{wish}/items", headers=H,
            json={"title": "Gewenst", "platform": "PS5", "kind": "Game", "barcode": "045496590420"})
item = client.get(f"/api/lists/{wish}/items").get_json()["items"][0]
assert item["barcode"] == "0045496590420", item
assert client.post(f"/api/lists/{wish}/items/{item['id']}/bought", json={}, headers=H).status_code == 200
assert client.get("/api/games").get_json()[0]["barcode"] == "0045496590420"

reply = client.get("/sw.js")
assert reply.status_code == 200 and "javascript" in reply.content_type
print("google, hardware en wishlist: geslaagd")

# Gewone verzoeken zetten geen cookie; anders kan een traag antwoord het uitloggen ongedaan maken.
assert "Set-Cookie" not in client.get("/api/games").headers

# ---------- compressie ----------
for path in ("/api/games", "/static/app.js", "/"):
    plain = client.get(path)
    packed = client.get(path, headers={"Accept-Encoding": "gzip"})
    assert "Content-Encoding" not in plain.headers, path
    if len(plain.data) >= 1000:
        assert packed.headers["Content-Encoding"] == "gzip", path
        assert gzip.decompress(packed.data) == plain.data, path
        again = client.get(path, headers={"Accept-Encoding": "gzip"})
        assert again.data == packed.data, path
