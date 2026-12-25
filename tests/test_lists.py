"""Test lijsten, delen en rechten."""
import io

import app
import db
import excel
from werkzeug.security import generate_password_hash

application = app.create_app()
with db.connect() as con:
    con.execute("DELETE FROM games")
    con.execute("DELETE FROM lists")
    owner = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    con.execute("DELETE FROM users WHERE username='gast'")
    guest = con.execute("INSERT INTO users (username, password_hash) VALUES ('gast',%s) RETURNING *",
                        (generate_password_hash("geheim123"),)).fetchone()


def login(user):
    client = application.test_client()
    with client.session_transaction() as session:
        session.update(uid=user["id"], sv=user["session_version"], csrf="c")
    return client


H = {"X-CSRF-Token": "c"}
me, other = login(owner), login(guest)


def post(client, url, data=None):
    return client.post(url, json=data or {}, headers=H)


def share(role):
    return me.put(f"/api/lists/{fav}/shares/{guest['id']}", json={"role": role}, headers=H).status_code


game = post(me, "/api/games", {"title": "A", "platform": "PS2", "location": "Zolder"}).get_json()["id"]
wish = me.get("/api/lists").get_json()["lists"][0]["id"]
fav = post(me, "/api/lists", {"name": "Favorieten"}).get_json()["id"]
assert post(me, f"/api/lists/{fav}/items", {"game_id": game}).status_code == 201
post(me, f"/api/lists/{fav}/items", {"game_id": game})  # twee keer is geen dubbel item
items = me.get(f"/api/lists/{fav}/items").get_json()["items"]
assert len(items) == 1 and "location" not in items[0], items

# Zonder delen is er geen toegang.
assert other.get(f"/api/lists/{fav}/items").status_code == 404
assert post(other, f"/api/lists/{fav}/items", {"title": "x"}).status_code == 404
assert share("read") == 200
assert other.get(f"/api/lists/{fav}/items").get_json()["list"]["role"] == "read"
assert post(other, f"/api/lists/{fav}/items", {"title": "x"}).status_code == 403
assert share("edit") == 200
assert post(other, f"/api/lists/{fav}/items", {"title": "Van gast"}).status_code == 201
# Bewerken geeft geen recht op beheer of op andermans collectie.
assert other.delete(f"/api/lists/{fav}", headers=H).status_code == 403
assert other.put(f"/api/lists/{fav}/shares/{owner['id']}", json={}, headers=H).status_code == 403
assert post(other, f"/api/lists/{fav}/items", {"game_id": game}).status_code == 403
assert other.delete(f"/api/games/{game}", headers=H).status_code == 404

# Opnieuw importeren met wissen houdt de lijst in stand.
workbook = excel.write_workbook([{**{f: None for _, f in excel.COLUMNS}, "title": "A",
                                  "platform": "PS2", "features": []}]).read()
assert me.post("/api/import", data={"file": (io.BytesIO(workbook), "a.xlsx"), "mode": "wipe"},
               headers=H, content_type="multipart/form-data").status_code == 200
items = me.get(f"/api/lists/{fav}/items").get_json()["items"]
assert sorted((i["title"], bool(i["game_id"])) for i in items) == [("A", True), ("Van gast", False)], items

assert share("") == 200
assert other.get(f"/api/lists/{fav}/items").status_code == 404

# Wishlist: gekocht verhuist naar collectie of hardware, precies een keer.
for data in ({"title": "Wens", "platform": "PS5"}, {"title": "DualSense", "kind": "Controller"}):
    post(me, f"/api/lists/{wish}/items", data)
for item in me.get(f"/api/lists/{wish}/items").get_json()["items"]:
    url = f"/api/lists/{wish}/items/{item['id']}/bought"
    assert post(me, url).status_code == 200
    assert post(me, url).status_code == 404
assert "Wens" in [g["title"] for g in me.get("/api/games").get_json()]
assert "DualSense" in [h["name"] for h in me.get("/api/hardware").get_json()]
assert me.delete(f"/api/lists/{wish}", headers=H).status_code == 400
print("Lijstentest geslaagd")
