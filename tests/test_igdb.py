"""Test cover art met een nagebootste IGDB (in de test is er geen echte sleutel)."""
import json
import os
import time

os.environ.update(IGDB_CLIENT_ID="test", IGDB_CLIENT_SECRET="test")

import app
import db
import igdb

JPEG = b"\xff\xd8\xff" + b"x" * 100
seen = []


def fake(url, data=None, headers=None):
    if url == igdb.TOKEN_URL:
        return json.dumps({"access_token": "t", "expires_in": 3600}).encode()
    if url == igdb.API_URL + "games":
        seen.append(data.decode())
        return json.dumps([{"name": "Iets anders", "cover": {"image_id": "co1"}},
                           {"name": "Black Flag", "cover": {"image_id": "co2"}}]).encode()
    assert url.endswith("/co2.jpg"), url
    return JPEG


igdb._http = fake
client = app.create_app().test_client()
with db.connect() as con:
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    con.execute("DELETE FROM games")
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
header = {"X-CSRF-Token": "c"}
target = next(l["id"] for l in client.get("/api/lists").get_json()["lists"] if l["kind"] == "games")
with db.connect() as con:
    ids = [con.execute("INSERT INTO games (owner_id, list_id, platform, title) "
                       "VALUES (%s,%s,%s,%s) RETURNING id",
                       (user["id"], target, platform, title)).fetchone()["id"]
           for platform, title in [("PS3", "Blackflag"), ("PS3", "Onbekend"), ("Evercade", "Black Flag")]]

assert client.post("/api/covers/fetch", headers=header).status_code == 200
for _ in range(100):
    status = client.get("/api/covers/status").get_json()
    if not status["running"]:
        break
    time.sleep(0.2)
assert (status["done"], status["found"], status["error"]) == (3, 1, None), status
assert "platforms = (9)" in seen[0], seen
assert client.get(f"/api/games/{ids[0]}/cover").data == JPEG
assert client.get(f"/api/games/{ids[1]}/cover").status_code == 404

assert len(client.get(f"/api/games/{ids[1]}/cover/search").get_json()) == 2
url = f"/api/games/{ids[1]}/cover/igdb"
assert client.post(url, json={"image": "../x"}, headers=header).status_code == 400
assert client.post(url, json={"image": "co2"}, headers=header).status_code == 200
assert client.get(f"/api/games/{ids[1]}/cover").data == JPEG
print("Covertest geslaagd")
