"""Test eigen beoordeling, 'nu aan het spelen' en de gegevens voor het dashboard."""
import collections
import glob
import io
import json
import re

import app
import db
import excel
import info

client = app.create_app().test_client()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}


def games():
    return client.get("/api/games").get_json()


new = client.post("/api/games", json={"title": "Spel", "platform": "PS4"}, headers=H).get_json()["id"]
assert games()[0]["rating"] is None and games()[0]["playing"] is False, games()
game = games()[0] | {"rating": "4", "playing": True}
assert client.put(f"/api/games/{new}", json=game, headers=H).status_code == 200
assert games()[0]["rating"] == 4 and games()[0]["playing"] is True, games()
for wrong in (0, 6, "veel"):
    assert excel.clean_rating(wrong) is None, wrong

# Export en opnieuw importeren behouden beide.
rows, _ = excel.read_workbook(io.BytesIO(client.get("/api/export").data))
assert rows[0]["rating"] == 4 and rows[0]["playing"] is True, rows[0]
reply = client.post("/api/import", data={"file": (io.BytesIO(client.get("/api/export").data), "a.xlsx"),
                                          "mode": "wipe"}, headers=H)
assert reply.status_code == 200, reply.get_data()
assert games()[0]["rating"] == 4 and games()[0]["playing"] is True, games()

data = {"for": info.key_for({"title": "Spel", "platform": "PS4"}), "genres": ["Racing"], "released": "1998-05-01"}
brief = info.brief(json.dumps(data), {"title": "Spel", "platform": "PS4"})
assert brief["genres"] == ["Racing"] and brief["year"] == 1998, brief
assert info.brief(None, {"title": "Spel", "platform": "PS4"}) == {"genres": [], "year": None, "score": None, "hours": None}
# Alle scripts delen één naamruimte: een dubbele naam overschrijft stilletjes de andere.
names = collections.Counter()
for path in glob.glob("static/*.js"):
    with open(path) as script:
        names.update(re.findall(r"^(?:async )?(?:function|const|let|class) +([\w$]+)", script.read(), re.M))
assert names and not [n for n, count in names.items() if count > 1], names.most_common(5)

print("beoordeling en spelen: geslaagd")
