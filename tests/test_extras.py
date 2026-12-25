"""Test uitlenen, prijzen, Excel-kolommen en series."""
import io
import json
import os

os.environ.setdefault("IGDB_CLIENT_ID", "test")
os.environ.setdefault("IGDB_CLIENT_SECRET", "test")

import app
import db
import excel
import igdb


def fake(url, data=None, headers=None):
    if "token" in url:
        return json.dumps({"access_token": "t", "expires_in": 3600}).encode()
    if url.endswith("/collections"):
        return json.dumps([{"id": 7, "name": "Zelda Extra", "games": [1, 2, 3]},
                           {"id": 5, "name": "Zelda", "games": [1]},
                           {"id": 9, "name": "Leeg"}]).encode()
    assert url.endswith("/games") and b"collections = (5)" in data, data
    return json.dumps([{"name": "Deel 1", "first_release_date": 500000000},
                       {"name": "Deel 2", "alternative_names": [{"name": "Part Two"}]},
                       {"name": "Deel 3", "first_release_date": 4000000000}]).encode()


igdb._http = fake
client = app.create_app().test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


def get(url):
    return client.get(url).get_json()


# Prijs en uitlenen.
base = {"title": "Part Two", "platform": "NES"}
game = client.post("/api/games", json={**base, "price": "12,50", "value": 30, "loaned_to": "Kim"},
                   headers=H).get_json()["id"]
row = get("/api/games")[0]
assert (row["price"], row["value"], row["loaned_to"]) == (12.5, 30.0, "Kim") and row["date_loaned"], row
hw = client.post("/api/hardware", json={"kind": "Controller", "name": "Pad", "status": "Werkt",
                                        "quantity": 2, "price": 20, "loaned_to": "Sam"},
                 headers=H).get_json()["id"]
assert [(r["type"], r["loaned_to"]) for r in get("/api/loans")] in (
    [("game", "Kim"), ("hardware", "Sam")], [("hardware", "Sam"), ("game", "Kim")])
assert client.post(f"/api/loans/hardware/{hw}/return", headers=H).status_code == 200
assert [r["type"] for r in get("/api/loans")] == ["game"]

# Excel: kolommen gaan heen en terug; een bestand zonder die kolommen laat ze staan.
exported = client.get("/api/export").data
games, warnings = excel.read_workbook(io.BytesIO(exported))
assert (games[0]["price"], games[0]["loaned_to"]) == (12.5, "Kim") and not warnings, games
preview = client.post("/api/import/preview", data={"file": (io.BytesIO(exported), "a.xlsx")},
                      headers=H, content_type="multipart/form-data").get_json()
assert preview["same"] == 1 and not preview["changed"], preview
assert excel.clean_money("€ 1.250,50") == 1250.5 and excel.clean_money("veel") is None

# Series: exacte naam eerst, bezit herkend via alternatieve naam.
found = get("/api/series?q=zelda")
assert [s["id"] for s in found] == [5, 7], found
parts = get("/api/series/5")
assert [p["owned"] for p in parts] == [[], ["NES"], []] and parts[2]["upcoming"], parts
assert client.post(f"/api/loans/game/{game}/return", headers=H).status_code == 200
assert get("/api/loans") == []
print("Extratest geslaagd")
