"""Test game-informatie met nagebootste IGDB en RAWG."""
import json
import os
import time

os.environ.update(IGDB_CLIENT_ID="test", IGDB_CLIENT_SECRET="test", RAWG_API_KEY="test")

import app
import db
import igdb
import info

calls = []
broken = set()


def fake(url, data=None, headers=None):
    if url == igdb.TOKEN_URL:
        return json.dumps({"access_token": "t", "expires_in": 3600}).encode()
    if url.startswith(info.RAWG_URL):
        return json.dumps({"results": [{"name": "Iets anders", "metacritic": 10},
                                       {"name": "Black Flag", "metacritic": 88, "slug": "bf"}]}).encode()
    query = data.decode()
    calls.append(query)
    if url.endswith("game_time_to_beats"):
        return json.dumps([{"hastily": 36000, "normally": 72000}]).encode()
    if "age_ratings" in query:
        if "age" in broken:
            raise ValueError("kapot")
        return json.dumps([{"age_ratings": [{"organization": {"name": "PEGI"},
                                             "rating_category": {"rating": "Eighteen"}}]}]).encode()
    if query.startswith("search"):
        return json.dumps([{"id": 1, "name": "Black Flag"}, {"id": 2, "name": "Anders"}]).encode()
    return json.dumps([{"name": "Black Flag" if "id = 1" in query else "Anders", "summary": "Piraten",
                        "involved_companies": [{"company": {"name": "Ubisoft"}, "publisher": True}],
                        "screenshots": [{"image_id": "abc1"}, {"image_id": "../x"}]}]).encode()


igdb._http = fake
client = app.create_app().test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


def add(title):
    return client.post("/api/games", json={"title": title, "platform": "PS3"}, headers=H).get_json()["id"]


def get(game):
    return client.get(f"/api/games/{game}/info").get_json()["info"]


game = add("Black Flag")
data = get(game)
assert data["found"] and data["publisher"] == ["Ubisoft"] and data["age"] == "18", data
assert data["metacritic"]["score"] == 88 and data["time"]["normally"] == 72000, data
assert data["screenshots"] == ["abc1"], data
count = len(calls)
assert get(game) == data and len(calls) == count  # uit de database

# Een mislukt onderdeel houdt de rest niet tegen; niet gevonden wordt onthouden.
broken.add("age")
other = add("Onbekend spel")
data = get(other)
assert not data["found"] and data["metacritic"] is None, data
chosen = client.post(f"/api/games/{other}/info", json={"id": 2}, headers=H).get_json()["info"]
assert chosen["found"] and chosen["name"] == "Anders" and chosen["age"] is None and chosen["chosen"], chosen
assert [r["id"] for r in client.get(f"/api/games/{other}/info/search").get_json()] == [1, 2]
# Titel aangepast: opnieuw zoeken.
client.put(f"/api/games/{other}", json={"title": "Black Flag", "platform": "PS3"}, headers=H)
assert get(other)["name"] == "Black Flag"

assert client.put("/api/preferences/info", json={"parts": ["time", "onzin"]}, headers=H).status_code == 200
assert 'data-info="time"' in client.get("/").get_data(as_text=True)
assert client.get("/api/games/999999/info").status_code == 404
# Releasedatum op de wishlist; een game die nog moet verschijnen wordt wekelijks ververst.
client.get("/api/lists")
wish = next(l["id"] for l in client.get("/api/lists").get_json()["lists"]
            if l["kind"] == "wishlist" and l["role"] == "own")
url = f"/api/lists/{wish}/items"
assert client.post(url, json={"title": "Black Flag", "platform": "PS3"}, headers=H).status_code == 201


def wished():
    return client.get(url).get_json()["items"][0]


item = wished()
assert item["released"] is None and item["stale"], item
assert client.get(f"{url}/{item['id']}/info").status_code == 200
later = time.strftime("%Y-%m-%d", time.gmtime(time.time() + 90 * 86400))
for age, stale in ((0, False), (8 * 86400, True)):
    with db.connect() as con:
        data = json.loads(con.execute("SELECT data FROM item_info").fetchone()["data"])
        data["released"] = later
        con.execute("UPDATE item_info SET data=%s, fetched=%s", (json.dumps(data), int(time.time()) - age))
    item = wished()
    assert item["released"] == later and item["stale"] is stale, item
with db.connect() as con:
    con.execute("DELETE FROM list_items WHERE list_id=%s", (wish,))
print("Informatietest geslaagd")
