"""Test de drie manieren van importeren."""
import io
import json

import app
import db
import excel

client = app.create_app().test_client()
with db.connect() as con:
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    con.execute("DELETE FROM games")
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")


def game(title, **extra):
    return {**{f: None for _, f in excel.COLUMNS}, "platform": "PS2", "title": title,
            "features": [], **extra}


def post(url, games, **form):
    data = {"file": (io.BytesIO(files[games]), "t.xlsx"), **form}
    response = client.post(url, data=data, headers={"X-CSRF-Token": "c"},
                           content_type="multipart/form-data")
    return response.status_code, response.get_json()


def titles():
    return sorted((g["title"], g["location"]) for g in client.get("/api/games").get_json())


files = {name: excel.write_workbook(rows).read() for name, rows in {
    "start": [game("A", location="Zolder"), game("B"), game("C"), game("C")],
    "new": [game("A", location="Kamer"), game("C"), game("C"), game("D")],
}.items()}

assert post("/api/import", "start", mode="wipe")[1]["imported"] == 4
_, diff = post("/api/import/preview", "start")
assert (diff["same"], diff["changed"], diff["new"], diff["removed"]) == (4, [], [], []), diff

_, diff = post("/api/import/preview", "new")
assert diff["same"] == 2 and [c["title"] for c in diff["changed"]] == ["A"], diff
assert [n["title"] for n in diff["new"]] == ["D"] and [r["title"] for r in diff["removed"]] == ["B"]
assert titles()[0] == ("A", "Zolder")  # controleren wijzigt niets

assert post("/api/import", "new", mode="select", fingerprint="oud", selected="[]")[0] == 400
pick = json.dumps([f"n{diff['new'][0]['index']}"])
status, result = post("/api/import", "new", mode="select", fingerprint=diff["fingerprint"], selected=pick)
assert (status, result["imported"], result["updated"], result["deleted"]) == (200, 1, 0, 0), result
assert ("A", "Zolder") in titles() and ("D", None) in titles()

result = post("/api/import", "new", mode="overwrite")[1]
assert (result["imported"], result["updated"], result["deleted"]) == (0, 1, 0), result
assert ("A", "Kamer") in titles() and ("B", None) in titles() and len(titles()) == 5

_, diff = post("/api/import/preview", "new")
pick = json.dumps([f"r{diff['removed'][0]['id']}"])
assert post("/api/import", "new", mode="select", fingerprint=diff["fingerprint"],
            selected=pick)[1]["deleted"] == 1
assert len(titles()) == 4
print("Importtest geslaagd")
