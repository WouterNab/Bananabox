"""Wishlist delen met een link."""
import io

from PIL import Image

import app as application
import db

web = application.create_app()
with db.connect() as con:
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
me, guest = web.test_client(), web.test_client()
with me.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}
own = [l for l in me.get("/api/lists").get_json()["lists"] if l["role"] == "own"]
wish = next(l["id"] for l in own if l["kind"] == "wishlist")
games = next(l["id"] for l in own if l["kind"] == "games")
with db.connect() as con:
    con.execute("DELETE FROM list_items WHERE list_id=%s", (wish,))
    con.execute("DELETE FROM share_links")
items = f"/api/lists/{wish}/items"
for data in ({"title": "Cadeau <b>", "platform": "PS5", "max_price": 42.5, "notes": "geheim",
              "barcode": "0711719440017"}, {"title": "Gamepad", "kind": "Controller"}):
    assert me.post(items, json=data, headers=H).status_code == 201
item = me.get(items).get_json()["items"][0]["id"]
out = io.BytesIO()
Image.new("RGB", (30, 40), "teal").save(out, "JPEG")
assert me.put(f"{items}/{item}/cover", data=out.getvalue(), headers=H).status_code == 200

url = f"/api/lists/{wish}/link"
assert me.get(url).get_json() == {"url": None}
assert guest.get(url).status_code == 401
assert me.put(f"/api/lists/{games}/link", headers=H).status_code == 400  # alleen de wishlist
assert me.put(url).status_code == 400  # zonder CSRF
link = me.put(url, headers=H).get_json()["url"]
assert me.put(url, headers=H).get_json()["url"] == link and len(link.rsplit("/", 1)[1]) >= 32
path = "/delen/" + link.rsplit("/", 1)[1]

page = guest.get(path)
text = page.get_data(as_text=True)
assert page.status_code == 200 and "Cadeau &lt;b&gt;" in text and "Gamepad" in text, text
assert "geheim" not in text and "42" not in text.split("<main", 1)[1] and "0711719440017" not in text
assert page.headers["Referrer-Policy"] == "no-referrer" and page.headers["Cache-Control"] == "no-store"
assert "noindex" in page.headers["X-Robots-Tag"] and "Set-Cookie" not in page.headers
cover = guest.get(f"{path}/cover/{item}")
assert cover.status_code == 200 and cover.data[:2] == b"\xff\xd8"
assert guest.get(f"{path}/cover/999999").status_code == 404
assert guest.get("/delen/onzin").status_code == 404
assert guest.get(f"{items}").status_code == 401  # de link geeft geen toegang tot de rest

assert me.delete(url, headers=H).get_json() == {"url": None}
assert guest.get(path).status_code == 404 and guest.get(f"{path}/cover/{item}").status_code == 404
assert me.put(url, headers=H).get_json()["url"] != link
# Eigen gebruikersnaam kiezen: uniek (ook met hoofdletters) en nooit een e-mailadres.
name = "/api/account/username"
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username IN ('bezet', 'Nieuwe Naam')")
    con.execute("INSERT INTO users (username, password_hash) VALUES ('bezet', '!')")
for bad in ("ab", "x" * 31, "iemand@gmail.com", "BeZeT", "<b>naam"):
    assert me.put(name, json={"username": bad}, headers=H).status_code == 400, bad
assert guest.put(name, json={"username": "gast"}, headers=H).status_code in (400, 401)
assert me.put(name, json={"username": "  Nieuwe   Naam "}, headers=H).get_json() == {"username": "Nieuwe Naam"}
assert me.put(name, json={"username": "nieuwe naam"}, headers=H).status_code == 200  # eigen naam
with db.connect() as con:
    con.execute("UPDATE users SET username=%s WHERE id=%s", (user["username"], user["id"]))
    con.execute("DELETE FROM users WHERE username='bezet'")
    con.execute("DELETE FROM share_links")
    con.execute("DELETE FROM list_items WHERE list_id=%s", (wish,))
print("deellink: geslaagd")
