"""Test meerdere tegelijk aanpassen, verzekeringsoverzicht en wishlist met prioriteit."""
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


def post(url, body, status=200):
    reply = client.post(url, json=body, headers=H)
    assert reply.status_code == status, (url, body, reply.status_code, reply.get_data())
    return reply.get_json()


ids = [post("/api/games", {"title": t, "platform": "PS2", "value": "1.250,50", "price": "10"}, 201)["id"]
       for t in ("Een", "Twee", "Drie")]
post("/api/hardware", {"kind": "Controller", "name": "Pad <b>", "platform": "ps2", "quantity": 2, "status": "Werkt",
                       "value": "15"}, 201)
other = post("/api/lists", {"name": "Zolder", "kind": "games"}, 201)["id"]

# ---------- meerdere tegelijk ----------
assert post("/api/games/bulk", {"ids": ids[:2], "changes": {"location": " Kast 3 ", "completion": "Started",
                                                            "list_id": other}})["changed"] == 2
games = {g["title"]: g for g in client.get("/api/games").get_json()}
assert games["Een"]["location"] == "Kast 3" and games["Twee"]["list_id"] == other
assert games["Twee"]["completion"] == "Started" and games["Drie"]["location"] is None
post("/api/games/bulk", {"ids": ids[:1], "changes": {"location": ""}})
assert {g["location"] for g in client.get("/api/games").get_json()} == {None, "Kast 3"}
for wrong in ({"ids": [], "changes": {"location": "x"}}, {"ids": ids, "changes": {}},
              {"ids": ids, "changes": {"title": "x"}}, {"ids": ["1"], "changes": {"location": "x"}}):
    post("/api/games/bulk", wrong, 400)
# Alles of niets: een onbekende game maakt de hele opdracht ongedaan.
assert client.post("/api/games/bulk", headers=H,
                   json={"ids": [ids[2], 10 ** 8], "changes": {"location": "x"}}).status_code in (403, 404)
assert next(g for g in client.get("/api/games").get_json() if g["title"] == "Drie")["location"] is None

# Een ander mag niet aan jouw games.
post("/api/users", {"username": "gast", "password": "wachtwoord12"}, 201)
with db.connect() as con:
    guest = con.execute("SELECT * FROM users WHERE username='gast'").fetchone()
stranger = app.create_app().test_client()
with stranger.session_transaction() as session:
    session.update(uid=guest["id"], sv=guest["session_version"], csrf="c")
assert stranger.post("/api/games/bulk", headers=H,
                     json={"ids": ids, "changes": {"location": "x"}}).status_code in (403, 404)
assert "Een" not in stranger.get("/overzicht").get_data(as_text=True)

# ---------- verzekeringsoverzicht ----------
page = client.get("/overzicht").get_data(as_text=True)
assert "€ 3.781,50" in page and "€ 30,00" in page and "Pad &lt;b&gt;" in page and "Een" in page
assert "<td>Een</td>" not in client.get("/overzicht?kort=1").get_data(as_text=True)
assert app.create_app().test_client().get("/overzicht").status_code == 302

# ---------- wishlist ----------
wish = next(x["id"] for x in client.get("/api/lists").get_json()["lists"] if x["kind"] == "wishlist")
post(f"/api/lists/{wish}/items", {"title": "Alfa"}, 201)
post(f"/api/lists/{wish}/items", {"title": "Zulu", "priority": "1", "max_price": "25,50"}, 201)
post(f"/api/lists/{wish}/items", {"title": "Mike", "priority": "9"}, 201)
items = client.get(f"/api/lists/{wish}/items").get_json()["items"]
assert [i["title"] for i in items] == ["Zulu", "Alfa", "Mike"], items
assert items[0]["max_price"] == 25.5 and items[2]["priority"] is None
assert client.put(f"/api/lists/{wish}/items/{items[1]['id']}", headers=H,
                  json={"title": "Alfa", "priority": 2, "max_price": ""}).status_code == 200
assert client.get(f"/api/lists/{wish}/items").get_json()["items"][1]["priority"] == 2
print("aanpassen, overzicht en wishlist: geslaagd")
