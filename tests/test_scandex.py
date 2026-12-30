"""Onbekende streepjescodes opzoeken, met nagebootste diensten."""
import io
import json
import os
import urllib.error

os.environ["SCANDEX_TOKEN"] = "geheim"

import app as application  # noqa: E402
import db  # noqa: E402
import scandex  # noqa: E402

calls = []
answers = {}


def fake(request, timeout):
    calls.append((request.full_url, request.get_header("Authorization")))
    service = "scandex" if "scandex" in request.full_url else "upc"
    answer = answers.get(service, 404)
    if isinstance(answer, int):
        raise urllib.error.HTTPError(request.full_url, answer, "", {}, None)
    return io.BytesIO(json.dumps(answer).encode())


scandex.urllib.request.urlopen = fake
client = application.create_app().test_client()
with db.connect() as con:
    user = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")


def ask(code):
    return client.get("/api/barcode/lookup?code=" + code)


answers["scandex"] = {"id": 1, "igdb_metadata": {"id": 5, "name": "God of War", "platform": {"id": 48}}}
assert ask("0711719546658").get_json() == {"name": "God of War", "platform": "ps4", "source": "ScanDex"}
assert calls[-1][1] == "geheim" and "value=0711719546658" in calls[-1][0]
before = len(calls)
ask("0711719546658")
assert len(calls) == before, "gevonden codes worden onthouden"

answers = {"scandex": 404, "upc": {"items": [{"title": "Ratchet & Clank - PlayStation 4 (PAL)"}]}}
reply = ask("4006381333931").get_json()
assert reply["source"] == "UPCitemdb" and reply["platform"] == "ps4", reply
answers = {}
assert ask("5030935999999").get_json() == {"name": None}
answers = {"scandex": 401}
assert "SCANDEX_TOKEN" in ask("5030935111111").get_json()["error"]
assert calls[-3][1] == "geheim" and calls[-2][1] == "Bearer geheim"
assert ask("abc").status_code == 400

os.environ.pop("SCANDEX_TOKEN")
before = len(calls)
assert ask("8888888888888").get_json() == {"name": None} and len(calls) == before, "uit zonder sleutel"
print("scandex: geslaagd")
