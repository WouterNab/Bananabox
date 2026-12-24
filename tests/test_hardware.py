"""Test hardware met een nagebootst Wikimedia Commons."""
import json

import app
import commons
import db

JPEG = b"\xff\xd8\xff" + b"x" * 50
THUMB = "https://thumb.wikimedia.org/a.jpg"


def fake(url):
    if url == THUMB:
        return JPEG
    return json.dumps({"query": {"pages": {"1": {"title": "File:PS2.jpg", "index": 1, "imageinfo": [{
        "mime": "image/jpeg", "thumburl": THUMB,
        "extmetadata": {"Artist": {"value": "<a href='x'>Evan</a>"}}}]}}}}).encode()


commons._http = fake
client = app.create_app().test_client()
with db.connect() as con:
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    con.execute("DELETE FROM hardware")
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
header = {"X-CSRF-Token": "c"}


def add(**extra):
    data = {"kind": "Console", "platform": "PS2", "name": "PS2", "color": "Zwart",
            "quantity": 1, "status": "Werkt", **extra}
    return client.post("/api/hardware", json=data, headers=header)


console = add().get_json()["id"]
pad = add(kind="Controller", name="DualShock 2", quantity=2, parent_id=console).get_json()["id"]
assert add(parent_id=None, quantity=0).status_code == 400
assert add(kind="Controller", parent_id=pad).status_code == 400
assert commons.suggestion("PS2", "PS2", "Zwart", "Console") == "PlayStation 2 black"
assert commons.suggestion("PS2 Slim", "PS2", "Zwart", "Console") == "PlayStation 2 Slim black"

found = client.get(f"/api/hardware/{console}/photos").get_json()
assert found["results"][0]["credit"].startswith("Evan"), found
url = f"/api/hardware/{console}/photos"
assert client.post(url, json={"title": "http://x"}, headers=header).status_code == 400
assert client.post(url, json={"title": "File:PS2.jpg"}, headers=header).status_code == 200
assert client.get(f"/api/hardware/{console}/cover").data == JPEG

assert client.delete(f"/api/hardware/{console}", headers=header).status_code == 200
rows = client.get("/api/hardware").get_json()
assert [(r["id"], r["parent_id"], r["quantity"]) for r in rows] == [(pad, None, 2)], rows
print("Hardwaretest geslaagd")
