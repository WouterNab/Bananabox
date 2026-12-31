"""Test lijsten (games en hardware), delen en rechten."""
import io

from PIL import Image

import app
import db
import excel
from werkzeug.security import generate_password_hash

application = app.create_app()
with db.connect() as con:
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


def put(client, url, data=None):
    return client.put(url, json=data or {}, headers=H)


def get(client, url):
    return client.get(url).get_json()


def share(list_id, role):
    return put(me, f"/api/lists/{list_id}/shares/{guest['id']}", {"role": role}).status_code


def titles(client, chosen="all"):
    return sorted(g["title"] for g in get(client, f"/api/games?list={chosen}"))


def upload(list_id, rows, mode, url="/api/import"):
    empty = {f: None for _, f in excel.COLUMNS}
    workbook = excel.write_workbook(
        [{**empty, "platform": "PS2", "features": [], "title": t} for t in rows]).read()
    return me.post(url, data={"file": (io.BytesIO(workbook), "a.xlsx"), "mode": mode,
                              "list_id": str(list_id)}, headers=H, content_type="multipart/form-data")


# Een nieuwe gebruiker begint met een gameslijst, een hardwarelijst en een wishlist.
start = get(me, "/api/lists")["lists"]
assert [(l["kind"], l["name"]) for l in start] == [
    ("games", "Mijn collectie"), ("hardware", "Mijn hardware"), ("wishlist", "Wishlist")], start
main, hw, wish = (l["id"] for l in start)
assert len(get(me, "/api/lists")["lists"]) == 3  # niet nog eens aangemaakt

assert put(me, f"/api/lists/{main}", {"name": "Thuis"}).status_code == 200
assert post(me, "/api/lists", {"name": "zonder soort"}).status_code == 400
assert me.delete(f"/api/lists/{main}", headers=H).status_code == 400  # enige gameslijst
assert me.delete(f"/api/lists/{hw}", headers=H).status_code == 400
retro = post(me, "/api/lists", {"name": "Retro", "kind": "games"}).get_json()["id"]
attic = post(me, "/api/lists", {"name": "Zolder", "kind": "hardware"}).get_json()["id"]

# Zonder lijst komt iets in de eerste lijst.
game = post(me, "/api/games", {"title": "A", "platform": "PS2", "location": "Zolder"}).get_json()["id"]
post(me, "/api/games", {"title": "B", "platform": "NES", "list_id": retro})
assert titles(me, main) == ["A"] and titles(me, retro) == ["B"] and titles(me) == ["A", "B"]
assert post(me, "/api/games", {"title": "x", "platform": "PS2", "list_id": hw}).status_code == 400

# Import raakt alleen de gekozen lijst, ook bij wissen.
preview = upload(retro, ["C"], "select", "/api/import/preview").get_json()
assert preview["list"] == "Retro" and [r["title"] for r in preview["removed"]] == ["B"], preview
assert upload(retro, ["C"], "wipe").status_code == 200
assert titles(me, main) == ["A"] and titles(me, retro) == ["C"]
assert upload(hw, ["C"], "wipe").status_code == 400

# Een game ook op een andere lijst zetten; de koppeling overleeft opnieuw importeren.
assert post(me, f"/api/lists/{retro}/games/{game}").status_code == 201
assert titles(me, retro) == ["A", "C"] and titles(me) == ["A", "C"]
assert upload(main, ["A"], "wipe").status_code == 200
assert titles(me, retro) == ["A", "C"]
game = get(me, f"/api/games?list={main}")[0]["id"]
assert get(me, f"/api/games/{game}/lists")[0]["member"]
assert me.delete(f"/api/lists/{retro}/games/{game}", headers=H).status_code == 200
assert titles(me, retro) == ["C"]
put(me, f"/api/games/{game}", {"title": "A", "platform": "PS2", "location": "Zolder"})

# Delen: zonder delen geen toegang, lezen ziet geen locatie, bewerken mag de games wijzigen.
change = {"title": "A2", "platform": "PS2", "location": "Kast"}
assert other.get(f"/api/games?list={main}").status_code == 404
assert put(other, f"/api/games/{game}", change).status_code == 404
assert share(main, "read") == 200
seen = get(other, f"/api/games?list={main}")
assert seen[0]["location"] is None and not seen[0]["can_edit"] and titles(other) == [], seen
assert put(other, f"/api/games/{game}", change).status_code == 403
assert post(other, "/api/games", {"title": "x", "platform": "PS2", "list_id": main}).status_code == 403
assert other.get(f"/api/export?list={main}").status_code == 200
assert share(main, "edit") == 200
assert get(other, f"/api/games?list={main}")[0]["location"] == "Zolder"
assert put(other, f"/api/games/{game}", change).status_code == 200
assert post(other, "/api/games", {"title": "Van gast", "platform": "PS2",
                                  "list_id": main}).status_code == 201
assert titles(me, main) == ["A2", "Van gast"] and titles(other) == []
# Bewerken geeft geen recht op beheer, verplaatsen, importeren of andere lijsten.
theirs = get(other, "/api/lists")["lists"]
own_list = next(l["id"] for l in theirs if l["kind"] == "games" and l["role"] == "own")
assert put(other, f"/api/games/{game}", {**change, "list_id": own_list}).status_code == 403
assert other.delete(f"/api/lists/{main}", headers=H).status_code == 403
assert put(other, f"/api/lists/{main}/shares/{owner['id']}", {}).status_code == 403
assert other.get(f"/api/games?list={retro}").status_code == 404
assert share(main, "") == 200
assert other.get(f"/api/games?list={main}").status_code == 404

# Hardware: eigen lijsten, console met controller verhuist samen, delen.
base = {"kind": "Console", "name": "PS2", "status": "Werkt", "quantity": 1, "notes": "doos"}
console = post(me, "/api/hardware", base).get_json()["id"]
pad = {**base, "kind": "Controller", "name": "Pad", "parent_id": console}
assert post(me, "/api/hardware", {**pad, "list_id": attic}).status_code == 400  # andere lijst
pad_id = post(me, "/api/hardware", pad).get_json()["id"]
assert put(me, f"/api/hardware/{console}", {**base, "list_id": attic}).status_code == 200
assert sorted(h["name"] for h in get(me, f"/api/hardware?list={attic}")) == ["PS2", "Pad"]
assert get(me, f"/api/hardware?list={hw}") == []
assert other.get(f"/api/hardware?list={attic}").status_code == 404
assert share(attic, "read") == 200
assert get(other, f"/api/hardware?list={attic}")[0]["notes"] is None
assert other.delete(f"/api/hardware/{pad_id}", headers=H).status_code == 403
assert share(attic, "edit") == 200
assert other.delete(f"/api/hardware/{pad_id}", headers=H).status_code == 200

# Lijst verwijderen neemt de eigen inhoud mee.
assert me.delete(f"/api/lists/{attic}", headers=H).status_code == 200
assert get(me, "/api/hardware") == []

# Wishlist: gekocht gaat naar de gekozen lijst, precies een keer.
for data in ({"title": "Wens", "platform": "PS5"}, {"title": "DualSense", "kind": "Controller"}):
    post(me, f"/api/lists/{wish}/items", data)
assert post(me, f"/api/lists/{main}/items", {"title": "x"}).status_code == 400

# Een wens houdt zijn barcode en krijgt een foto, die bij Gekocht meeverhuist.
wishes = {i["title"]: i for i in get(me, f"/api/lists/{wish}/items")["items"]}
url = f"/api/lists/{wish}/items/{wishes['Wens']['id']}"
keep = {"title": "Wens", "platform": "PS5", "barcode": "0711719440017"}
assert me.put(url, json=keep, headers=H).status_code == 200
assert me.put(url, json={"title": "Wens", "platform": "PS5"}, headers=H).status_code == 200
assert get(me, f"/api/lists/{wish}/items")["items"][-1]["barcode"] == "0711719440017"
out = io.BytesIO()
Image.new("RGB", (40, 60), "navy").save(out, "JPEG")
photo = out.getvalue()
assert me.put(url + "/cover", data=b"tekst", headers=H).status_code == 400
assert me.put(url + "/cover", data=photo, headers=H).status_code == 200
stored = me.get(url + "/cover").data  # opnieuw opgeslagen door de server
assert stored.startswith(b"\xff\xd8\xff")
assert other.get(url + "/cover").status_code == 404
assert other.put(url + "/cover", data=photo, headers=H).status_code == 404
assert get(me, url + "/info") == {"configured": False}
assert [i["photo"] is not None for i in get(me, f"/api/lists/{wish}/items")["items"]
        if i["title"] == "Wens"] == [True]
pad = f"/api/lists/{wish}/items/{wishes['DualSense']['id']}"
assert me.put(pad + "/cover", data=photo, headers=H).status_code == 200
for item in get(me, f"/api/lists/{wish}/items")["items"]:
    url = f"/api/lists/{wish}/items/{item['id']}/bought"
    chosen = {"list_id": retro} if item["kind"] == "Game" else {}
    assert post(me, url, chosen).status_code == 200
    assert post(me, url, chosen).status_code == 404
bought = [g for g in get(me, "/api/games") if g["title"] == "Wens"][0]
assert bought["list_id"] == retro and bought["barcode"] == "0711719440017"
assert me.get(f"/api/games/{bought['id']}/cover").data == stored
gear = [h for h in get(me, f"/api/hardware?list={hw}") if h["name"] == "DualSense"][0]
assert me.get(f"/api/hardware/{gear['id']}/cover").data.startswith(b"\xff\xd8\xff")
assert "Wens" in titles(me, retro)
assert "DualSense" in [h["name"] for h in get(me, f"/api/hardware?list={hw}")]
assert me.delete(f"/api/lists/{wish}", headers=H).status_code == 400
assert me.delete(f"/api/lists/{retro}", headers=H).status_code == 200
assert titles(me) == ["A2", "Van gast"]
print("Lijstentest geslaagd")
