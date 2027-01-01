"""Test de eBay-proef met een nagebootste eBay."""
import io
import json
import os
import urllib.error

import app as application
import db
import ebay

web = application.create_app()
with db.connect() as con:
    admin = con.execute("SELECT * FROM users WHERE is_admin ORDER BY id LIMIT 1").fetchone()
client = web.test_client()
with client.session_transaction() as session:
    session.update(uid=admin["id"], sv=admin["session_version"], csrf="c")
H = {"X-CSRF-Token": "c"}
asked = []


def ask(text):
    return client.post("/api/ebay/test", json={"q": text}, headers=H).get_json()


def fake(req):
    asked.append((req.full_url, dict(req.header_items())))
    if req.full_url == ebay.TOKEN_URL:
        return {"access_token": "bewijs"}
    return {"total": 12, "itemSummaries": [{"title": "Minecraft PS4", "price": {"value": "14.50", "currency": "EUR"}}]}


os.environ.pop("EBAY_APP_ID", None)
ebay._call = fake
assert "EBAY_APP_ID" in ask("Minecraft")["error_text"] and not asked
os.environ.update(EBAY_APP_ID="app", EBAY_CERT_ID="geheim")
result = ask("Minecraft PS4")
assert result["total"] == 12 and result["items"][0]["price"] == "14.50", result
assert "q=Minecraft+PS4" in asked[-1][0] and asked[-1][1]["Authorization"] == "Bearer bewijs"
ask("5030935111111")
assert "gtin=5030935111111" in asked[-1][0]


def refuse(req):
    body = io.BytesIO(json.dumps({"error_description": "client authentication failed"}).encode())
    raise urllib.error.HTTPError(req.full_url, 401, "no", {}, body)


ebay._call = refuse
text = ask("x")["error_text"]
assert "401" in text and "client authentication failed" in text and "geheim" not in text, text
assert web.test_client().post("/api/ebay/test", json={"q": "x"}).status_code in (400, 401)
print("ebay: geslaagd")
