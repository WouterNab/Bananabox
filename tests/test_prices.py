"""Test het ophalen van waarden, met een nagebootste eBay."""
import os
import time
import urllib.parse

import app as application
import db
import ebay
import prices

web = application.create_app()
prices.PAUSE = 0
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username='prijzen'")
    con.execute("INSERT INTO users (username, password_hash) VALUES ('prijzen', '!')")
    user = con.execute("SELECT * FROM users WHERE username='prijzen'").fetchone()
client = web.test_client()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}
client.get("/api/lists")

# welke advertenties tellen mee
fifa = {"title": "FIFA", "platform": "PS4", "barcode": ""}
assert prices.fits(fifa, "FIFA - PlayStation 4 (PS4) compleet", False)
for bad in ("FIFA 2 PS4", "FIFA PS3", "FIFA PS4 alleen hoesje", "Lege doos FIFA PS4", "NBA PS4"):
    assert not prices.fits(fifa, bad, False), bad
assert prices.fits({**fifa, "title": "Assassin's Creed IV"}, "Assassins Creed IV PS4", False)
assert not prices.fits({**fifa, "platform": "Xbox"}, "FIFA Xbox 360", False)
assert not prices.fits({**fifa, "platform": "Wii"}, "FIFA Wii U", False)
assert prices.average([1, 10, 10, 10, 500]) == 10


def add(title, **more):
    return client.post("/api/games", json={"title": title, "platform": "PS4", **more}, headers=H).get_json()["id"]


empty, typed, unknown = add("Minecraft"), add("Minecraft", value=99), add("Onbekend")
asked = []


def fake(req):
    if req.full_url == ebay.TOKEN_URL:
        return {"access_token": "t"}
    query = urllib.parse.parse_qs(req.full_url.split("?", 1)[1])
    asked.append(query)
    if query.get("q") != ["Minecraft PS4"]:
        return {}
    return {"itemSummaries": [{"title": "Minecraft PS4", "price": {"value": v, "currency": "EUR"}}
                              for v in ("10.00", "12.00", "14.50")]
            + [{"title": "Minecraft PS4", "price": {"value": "900", "currency": "GBP"}}]}


ebay._call = fake
os.environ.pop("EBAY_APP_ID", None)
assert client.get("/api/prices/status").get_json()["configured"] is False
assert client.post("/api/prices/fetch", headers=H).get_json()["running"] is False
os.environ.update(EBAY_APP_ID="a", EBAY_CERT_ID="b")


def run():
    assert client.post("/api/prices/fetch", headers=H).status_code == 200
    for _ in range(100):
        status = client.get("/api/prices/status").get_json()
        if not status["running"]:
            return status
        time.sleep(0.1)
    raise AssertionError("blijft lopen")


def games():
    return {g["id"]: g for g in client.get("/api/games").get_json()}


status = run()
assert (status["done"], status["found"], status["error"]) == (2, 1, None), status
found = games()
assert found[empty]["value"] == 12.17 and found[empty]["market"]["listings"] == 3, found[empty]
assert found[typed]["value"] == 99 and found[typed]["market"] is None
assert found[unknown]["value"] is None
# binnen een week niet opnieuw
before = len(asked)
assert run()["done"] == 0 and len(asked) == before
# na een week wel, maar een zelf aangepaste waarde blijft
client.put(f"/api/games/{empty}", json={"title": "Minecraft", "platform": "PS4", "value": 20}, headers=H)
with db.connect() as con:
    con.execute("UPDATE game_prices SET checked=0")
assert run()["done"] == 1 and games()[empty]["value"] == 20
# een weigering van eBay komt als melding terug
with db.connect() as con:
    con.execute("UPDATE game_prices SET checked=0")


def refuse(req):
    raise ebay.Failed("geweigerd")


ebay._call = refuse
assert run()["error"] == "geweigerd"
with db.connect() as con:
    con.execute("DELETE FROM users WHERE username='prijzen'")
print("prijzen: geslaagd")
