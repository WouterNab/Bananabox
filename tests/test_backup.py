"""Volledige back-up maken en terugzetten."""
import io
import json
import zipfile

from PIL import Image
from werkzeug.security import generate_password_hash

import app as application
import db

web = application.create_app()
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username IN ('kopie','vreemde')")
    for name in ("kopie", "vreemde"):
        con.execute("INSERT INTO users (username, password_hash) VALUES (%s,%s)",
                    (name, generate_password_hash("wachtwoord123")))
    users = {r["username"]: r for r in con.execute("SELECT * FROM users").fetchall()}
H = {"X-CSRF-Token": "c"}


def browser(name):
    client = web.test_client()
    with client.session_transaction() as session:
        session.update(uid=users[name]["id"], sv=users[name]["session_version"], csrf="c")
    client.get("/api/lists")
    return client


me, other = browser("kopie"), browser("vreemde")
out = io.BytesIO()
Image.new("RGB", (30, 40), "teal").save(out, "JPEG")
photo = out.getvalue()


def post(url, data):
    reply = me.post(url, json=data, headers=H)
    assert reply.status_code in (200, 201), (url, reply.data)
    return reply.get_json()


def lists(client):
    return {(l["kind"], l["name"]): l["id"] for l in client.get("/api/lists").get_json()["lists"]
            if l["role"] == "own"}


def snapshot(client):
    games = sorted((g["title"], g["platform"], g["value"], g["location"], bool(g["cover"]))
                   for g in client.get("/api/games").get_json())
    gear = client.get("/api/hardware").get_json()
    names = {h["id"]: h["name"] for h in gear}
    gear = sorted((h["name"], h["kind"], names.get(h["parent_id"]), bool(h["photo"])) for h in gear)
    wish = next(i for (kind, _), i in lists(client).items() if kind == "wishlist")
    wishes = sorted((i["title"], i["priority"], i["max_price"], bool(i["photo"]))
                    for i in client.get(f"/api/lists/{wish}/items").get_json()["items"])
    return games, gear, wishes


retro = post("/api/lists", {"name": "Retro", "kind": "games"})["id"]
game = post("/api/games", {"title": "Bewaard", "platform": "PS2", "value": 12.5, "location": "Zolder"})
post("/api/games", {"title": "Oud", "platform": "SNES", "list_id": retro})
assert me.put(f"/api/games/{game['id']}/cover", data=photo, headers=H).status_code == 200
post(f"/api/lists/{retro}/games/{game['id']}", {})
console = post("/api/hardware", {"name": "Console", "kind": "Console", "status": "Werkt", "quantity": 1})["id"]
post("/api/hardware", {"name": "Pad", "kind": "Controller", "status": "Werkt", "quantity": 2,
                       "parent_id": console})
wish = next(i for (kind, _), i in lists(me).items() if kind == "wishlist")
item = post(f"/api/lists/{wish}/items", {"title": "Wens", "priority": 1, "max_price": 30})
wish_id = me.get(f"/api/lists/{wish}/items").get_json()["items"][0]["id"]
assert me.put(f"/api/lists/{wish}/items/{wish_id}/cover", data=photo, headers=H).status_code == 200

before = snapshot(me)
reply = me.get("/api/backup")
assert reply.status_code == 200 and reply.mimetype == "application/zip"
backup = reply.data
with zipfile.ZipFile(io.BytesIO(backup)) as archive:
    text = archive.read("data.json").decode()
    assert "password" not in text and "owner" in text and len(archive.namelist()) == 3, archive.namelist()


def restore(client, data):
    return client.post("/api/backup/restore", data={"file": (io.BytesIO(data), "b.zip")}, headers=H,
                       content_type="multipart/form-data")


# Na wijzigingen komt de oude stand terug; een nieuwe lijst blijft staan.
post("/api/games", {"title": "Later", "platform": "PS5"})
extra = post("/api/lists", {"name": "Nieuw", "kind": "games"})["id"]
post("/api/games", {"title": "Blijft", "platform": "PS5", "list_id": extra})
reply = restore(me, backup)
assert reply.status_code == 200, reply.data
assert reply.get_json() == {"games": 2, "hardware": 2, "wishes": 1}, reply.get_json()
after = snapshot(me)
assert [g for g in after[0] if g[0] != "Blijft"] == before[0] and len(after[0]) == len(before[0]) + 1
assert after[1:] == before[1:], (after, before)
linked = me.get(f"/api/games?list={lists(me)[('games', 'Retro')]}").get_json()
assert sorted(g["title"] for g in linked) == ["Bewaard", "Oud"], linked

# Terugzetten bij een ander account raakt het origineel niet.
assert restore(other, backup).status_code == 200
assert snapshot(other) == before
assert snapshot(me) == after


def make(data, **files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("data.json", data if isinstance(data, str) else json.dumps(data))
        for name, content in files.items():
            archive.writestr("img/" + name, content)
    return out.getvalue()


empty = {"app": "bananabox", "version": 1, "lists": [], "games": [], "hardware": [], "wishes": [], "links": []}
for bad in (b"geen zip", make("kapot"), make({"app": "iets"}), make({**empty, "version": 9}),
            make({**empty, "games": "x"})):
    assert restore(me, bad).status_code == 400
# Andermans lijst-id, een te grote foto en rare informatie doen niets.
huge = io.BytesIO()
Image.new("RGB", (6000, 10)).save(huge, "JPEG")
crafted = {**empty, "lists": [{"id": lists(other)[("games", "Retro")], "name": "Retro", "kind": "games"}],
           "games": [{"id": 1, "list_id": lists(other)[("games", "Retro")], "title": "Vreemd",
                      "platform": "PS2", "image": "img/0", "info": '{"genres": 5, "released": "ooit"}'}]}
assert restore(me, make(crafted, **{"0": huge.getvalue()})).status_code == 200
mine = me.get("/api/games").get_json()
assert [g["cover"] for g in mine if g["title"] == "Vreemd"] == [None]
assert snapshot(other) == before
assert web.test_client().get("/api/backup").status_code == 401
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username IN ('kopie','vreemde')")
print("back-up: geslaagd")
