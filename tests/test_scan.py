"""Test streepjescodes, informatie voor alle games en de velden om op te sorteren."""
import io
import json
import os
import shutil
import time

os.environ.update(IGDB_CLIENT_ID="test", IGDB_CLIENT_SECRET="test")

import app
import db
import excel
import frontcover
import igdb

calls = []


def fake(url, data=None, headers=None):
    if url == igdb.TOKEN_URL:
        return json.dumps({"access_token": "t", "expires_in": 3600}).encode()
    query = data.decode()
    calls.append(query)
    if url.endswith("game_time_to_beats"):
        return json.dumps([{"normally": 27000}]).encode()
    if "age_ratings" in query:
        return b"[]"
    if query.startswith("search"):
        return json.dumps([{"id": 1, "name": "Kort Spel"}]).encode()
    return json.dumps([{"name": "Kort Spel", "aggregated_rating": 91.4}]).encode()


igdb._http = fake
client = app.create_app().test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


def games():
    return client.get("/api/games").get_json()


# Streepjescode: UPC en EAN zijn hetzelfde, en alleen cijfers tellen.
assert excel.clean_barcode("045496 590420") == "0045496590420"
assert excel.clean_barcode(5026555423175.0) == "5026555423175"
assert excel.clean_barcode("abc") is None
for title in ("Kort Spel", "Kort Spel", "Onbekend"):
    assert client.post("/api/games", json={"title": title, "platform": "PS3",
                                           "barcode": "045496590420"}, headers=H).status_code == 201
assert games()[0]["barcode"] == "0045496590420"
assert games()[0]["score"] is None and games()[0]["hours"] is None

# Export en import behouden de code.
exported = client.get("/api/export").data
rows, _ = excel.read_workbook(io.BytesIO(exported))
assert rows[0]["barcode"] == "0045496590420", rows[0]


def ean13(code):
    """Tekent een EAN-13 streepjescode."""
    from PIL import Image, ImageDraw
    left = ["0001101", "0011001", "0010011", "0111101", "0100011",
            "0110001", "0101111", "0111011", "0110111", "0001011"]
    parity = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
              "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL"]
    right = ["".join("1" if b == "0" else "0" for b in p) for p in left]
    bits = "101"
    for digit, kind in zip(code[1:7], parity[int(code[0])]):
        bits += left[int(digit)] if kind == "L" else right[int(digit)][::-1]
    bits += "01010" + "".join(right[int(d)] for d in code[7:]) + "101"
    image = Image.new("L", (len(bits) * 4 + 80, 220), 255)
    draw = ImageDraw.Draw(image)
    for i, bit in enumerate(bits):
        if bit == "1":
            draw.rectangle([40 + i * 4, 20, 43 + i * 4, 200], fill=0)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


try:
    import zxingcpp  # noqa: F401
except ImportError:
    print("zxing-cpp niet geïnstalleerd: foto lezen niet getest")
else:
    found = client.post("/api/barcode", data=ean13("4006381333931"), headers=H).get_json()
    assert found == {"code": "4006381333931"}, found
    assert client.post("/api/barcode", data=b"geen foto", headers=H).status_code == 400

# Voorkant: de titel wint, ook met leesfouten; cijfers moeten kloppen.
titles = [{"title": t, "platform": "PS4"} for t in
          ("Minecraft", "Minecraft: Story Mode", "Playstation VR Worlds", "FIFA 18", "FIFA 19")]
found = frontcover.rank({"mihecraf", "mojang"}, titles)
assert found[0]["title"] == "Minecraft", found
assert [g["title"] for g in frontcover.rank({"fifa", "19"}, titles)][0] == "FIFA 19"
assert frontcover.rank({"qwerty"}, titles) == []
if shutil.which("tesseract"):
    from PIL import Image, ImageDraw, ImageFont
    picture = Image.new("L", (900, 1200), 255)
    ImageDraw.Draw(picture).text((80, 200), "ONBEKEND", fill=0, font=ImageFont.load_default(size=130))
    out = io.BytesIO()
    picture.save(out, "PNG")
    reply = client.post("/api/frontcover", data=out.getvalue(), headers=H).get_json()
    assert reply["ids"] == [g["id"] for g in games() if g["title"] == "Onbekend"], reply
    assert client.post("/api/frontcover", data=b"geen foto", headers=H).status_code == 400
else:
    print("tesseract niet geïnstalleerd: voorkant lezen niet getest")

# Informatie voor alle games: dubbele maar één keer opzoeken.
assert client.post("/api/info/fetch", headers=H).status_code == 200
for _ in range(100):
    status = client.get("/api/info/status").get_json()
    if not status["running"]:
        break
    time.sleep(0.2)
assert status["done"] == status["total"] == 3 and status["found"] == 2 and not status["error"], status
assert sum(q.startswith("search") for q in calls) == 2, calls
assert [(g["title"], g["score"], g["hours"]) for g in games()] == [
    ("Kort Spel", 91, 7.5), ("Kort Spel", 91, 7.5), ("Onbekend", None, None)], games()
count = len(calls)
client.post("/api/info/fetch", headers=H)
time.sleep(0.5)
assert client.get("/api/info/status").get_json()["total"] == 0 and len(calls) == count
print("scannen en sorteren: geslaagd")
