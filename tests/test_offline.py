"""Test offline gemaakte wijzigingen: niet dubbel, en botsingen worden gemeld."""
import app
import db

client = app.create_app().test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    con.execute("DELETE FROM users WHERE NOT is_admin")
    admin = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=admin["id"], sv=admin["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


def games():
    return client.get("/api/games").get_json()


# Twee keer hetzelfde kenmerk geeft één game; een ander kenmerk een tweede.
for key, status in (("a", 201), ("a", 200), ("b", 201)):
    reply = client.post("/api/games", json={"title": "Onderweg", "platform": "PS2"},
                        headers=H | {"X-Change-Id": key})
    assert reply.status_code == status, (key, reply.get_data())
assert len(games()) == 2
# Mislukte toevoeging mag daarna opnieuw met hetzelfde kenmerk.
assert client.post("/api/games", json={"title": ""}, headers=H | {"X-Change-Id": "c"}).status_code == 400
assert client.post("/api/games", json={"title": "C", "platform": "PS2"},
                   headers=H | {"X-Change-Id": "c"}).status_code == 201

wish = next(x["id"] for x in client.get("/api/lists").get_json()["lists"] if x["kind"] == "wishlist")
for _ in range(2):
    client.post(f"/api/lists/{wish}/items", json={"title": "Wens"}, headers=H | {"X-Change-Id": "w"})
assert len(client.get(f"/api/lists/{wish}/items").get_json()["items"]) == 1

game = games()[0]["id"]


def patch(changes, base, status=200):
    reply = client.patch(f"/api/games/{game}", json={"changes": changes, "base": base}, headers=H)
    assert reply.status_code == status, (changes, base, reply.status_code, reply.get_data())
    return reply.get_json()


def one():
    return next(g for g in games() if g["id"] == game)


patch({"location": "Kast", "playing": True, "rating": "4", "loaned_to": "Sam", "date_loaned": "2026-12-01"},
      {"location": None, "playing": False, "rating": None, "loaned_to": None, "date_loaned": None})
assert (one()["location"], one()["playing"], one()["rating"], one()["date_loaned"]) == (
    "Kast", True, 4, "2026-12-01")
# Nog eens versturen (antwoord was zoekgeraakt) geeft geen botsing.
patch({"location": "Kast"}, {"location": None})
# Intussen ergens anders gewijzigd: melden en niets aanpassen.
data = patch({"location": "Zolder", "rating": "5"}, {"location": "Oud", "rating": 4}, 409)
assert data["conflict"] == {"location": "Kast"} and one()["rating"] == 4
patch({"location": "Zolder"}, data["conflict"])
assert one()["location"] == "Zolder"
patch({"title": "Nee"}, {"title": "x"}, 400)
assert client.patch(f"/api/games/{game}", json={"changes": {"location": "x"}, "base": {}}).status_code == 400
expired = client.patch(f"/api/games/{game}", json={}, headers={"X-CSRF-Token": "oud", "X-Change-Id": "z"})
assert expired.status_code == 400 and expired.get_json()["expired"]
print("offline wijzigen: geslaagd")
