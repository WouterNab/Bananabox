"""Versie-informatie, met een nagebootste GitHub."""
import io
import json
import os

os.environ.update(APP_SHA="abc1234def", APP_DATE="2026-12-31", APP_BUILT="2026-12-31")

import app as application  # noqa: E402
import about  # noqa: E402
import db  # noqa: E402

calls = []
head = ["abc1234def"]


def fake(request, timeout):
    calls.append(request.full_url)
    if head[0] is None:
        raise OSError("geen internet")
    return io.BytesIO(json.dumps({"workflow_runs": [{"head_sha": head[0]}]}).encode())


about.urllib.request.urlopen = fake
client = application.create_app().test_client()
with db.connect() as con:
    user = con.execute("SELECT * FROM users WHERE is_admin ORDER BY id LIMIT 1").fetchone()
assert client.get("/api/about").status_code == 401
with client.session_transaction() as session:
    session.update(uid=user["id"], sv=user["session_version"], csrf="c")


def ask():
    about._known.update(at=0, sha=None)
    return client.get("/api/about").get_json()


reply = ask()
assert reply["version"] == "2026.12.31" and reply["commit"] == "abc1234" and reply["newer"] is False, reply
client.get("/api/about")
assert len(calls) == 1, "antwoord wordt onthouden"
head[0] = "fff0000"
assert ask()["newer"] is True
head[0] = None
assert ask()["newer"] is None
os.environ["APP_SHA"] = ""
before = len(calls)
assert ask()["newer"] is None and len(calls) == before
print("versie-informatie: geslaagd")
