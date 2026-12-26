"""Test zelf een account maken met Google, goedkeuren, en delen op naam of adres."""
import base64
import json
import os
import time
import urllib.parse

os.environ.update(GOOGLE_CLIENT_ID="test-id", GOOGLE_CLIENT_SECRET="test-secret",
                  PUBLIC_URL="https://voorbeeld.test")

import app
import db
import google_login

web = app.create_app()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    con.execute("DELETE FROM users WHERE NOT is_admin")
    con.execute("DELETE FROM settings WHERE key='signup'")
    con.execute("UPDATE users SET email=NULL, google_sub=NULL")
    admin = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()


def browser_for(user):
    browser = web.test_client()
    with browser.session_transaction() as session:
        session.update(uid=user["id"], sv=user["session_version"], csrf="c")
    return browser


boss, H = browser_for(admin), {"X-CSRF-Token": "c"}
game = boss.post("/api/games", json={"title": "Geheim", "platform": "PS2", "location": "Zolder"},
                 headers=H).get_json()["id"]


def google(sub, email, verified=True):
    """Geeft de browser en het antwoord na terugkomst van Google."""
    browser = web.test_client()
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(browser.get("/auth/google").location).query))
    claims = {"iss": "https://accounts.google.com", "aud": "test-id", "exp": time.time() + 60,
              "nonce": query["nonce"], "sub": sub, "email": email, "email_verified": verified}
    encoded = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    google_login._token = lambda code: f"kop.{encoded}.handtekening"
    return browser, browser.get("/auth/google/callback", query_string={"code": "x", "state": query["state"]})


def finish(browser, name):
    with browser.session_transaction() as session:
        token = session.get("csrf")
    return browser.post("/auth/signup", data={"username": name, "csrf": token})


def logged_in(browser):
    return browser.get("/api/games").status_code == 200


def mode(value):
    assert boss.put("/api/settings/signup", json={"mode": value}, headers=H).status_code == 200


# Standaard uit: een onbekend account komt niet binnen en kan niets aanmaken.
browser, reply = google("1", "piet@gmail.com")
assert "hoort niet bij een gebruiker" in reply.get_data(as_text=True) and not logged_in(browser)
assert "verlopen" in finish(browser, "Piet").get_data(as_text=True)

mode("approve")
assert "Nog geen account" in web.test_client().get("/login").get_data(as_text=True)
browser, reply = google("1", "piet@gmail.com", verified=False)
assert "hoort niet bij" in reply.get_data(as_text=True)
browser, reply = google("1", "piet@gmail.com")
assert "Account maken" in reply.get_data(as_text=True) and not logged_in(browser)
assert browser.post("/auth/signup", data={"username": "Piet"}).status_code == 400  # zonder CSRF
for bad in ("x", "a@b.nl", "<script>"):
    assert "Kies 3 tot 30" in finish(browser, bad).get_data(as_text=True), bad
assert "bestaat al" in finish(browser, admin["username"].upper()).get_data(as_text=True)
assert "aanvraag is verstuurd" in finish(browser, "Piet").get_data(as_text=True)
assert not logged_in(browser)
again, reply = google("1", "piet@gmail.com")
assert "wacht nog op goedkeuring" in reply.get_data(as_text=True) and not logged_in(again)
assert web.test_client().post("/login", data={"username": "Piet", "password": "!"}).status_code != 302

users = boss.get("/api/users").get_json()
piet = next(u for u in users if u["username"] == "Piet")
assert not piet["approved"] and "Gebruikers (1)" in boss.get("/").get_data(as_text=True)
main = next(x["id"] for x in boss.get("/api/lists").get_json()["lists"] if x["kind"] == "games")


def share(who, role="read"):
    return boss.post(f"/api/lists/{main}/shares", json={"who": who, "role": role}, headers=H)


assert share("Piet").status_code == 404  # nog niet goedgekeurd
assert boss.post(f"/api/users/{piet['id']}/approve", headers=H).status_code == 200
browser, reply = google("1", "piet@gmail.com")
assert reply.status_code == 302 and logged_in(browser)

# Een nieuwe gebruiker ziet niets van een ander.
page = browser.get("/").get_data(as_text=True)
assert "Wachtwoord wijzigen" not in page and 'id="signupmode"' not in page
assert browser.get("/api/games").get_json() == []
data = browser.get("/api/lists").get_json()
assert data["people"] == [] and {x["role"] for x in data["lists"]} == {"own"}
with browser.session_transaction() as session:
    token = {"X-CSRF-Token": session["csrf"]}
for url in ("/api/games?list=%d" % main, f"/api/lists/{main}/items", "/api/users"):
    assert browser.get(url).status_code in (400, 403, 404), url
assert browser.put("/api/settings/signup", json={"mode": "open"}, headers=token).status_code == 403
assert browser.post(f"/api/users/{piet['id']}/approve", headers=token).status_code == 403
assert browser.delete(f"/api/games/{game}", headers=token).status_code in (403, 404)

# Delen op naam of adres, met lees- of schrijfrechten.
assert share("niemand").status_code == 404
assert share(admin["username"]).status_code == 404  # niet met jezelf
assert share("PIET@gmail.com").get_json()["username"] == "Piet"
seen = browser.get(f"/api/games?list={main}").get_json()
assert seen[0]["title"] == "Geheim" and seen[0]["location"] is None and not seen[0]["can_edit"]
assert share("piet", "edit").status_code == 200
assert browser.get(f"/api/games?list={main}").get_json()[0]["can_edit"]
assert [p["username"] for p in boss.get("/api/lists").get_json()["people"]] == ["Piet"]

mode("open")
browser, reply = google("2", "klaas@voorbeeld.nl")
assert finish(browser, "Klaas").status_code == 302 and logged_in(browser)
assert browser.get("/api/games").get_json() == []

# Een adres van een bestaand account wordt nooit overgenomen.
boss.put(f"/api/users/{admin['id']}/email", json={"email": "ik@eigen.test"}, headers=H)
browser, reply = google("3", "ik@eigen.test")
assert "hoort niet bij" in reply.get_data(as_text=True)
mode("off")

# ---------- statistieken ----------
stats = boss.get("/api/stats").get_json()
assert (stats["users"], stats["waiting"], stats["shared"], stats["games"]) == (3, 0, 1, 1), stats
assert stats["lists"] == stats["game_lists"] + stats["hardware_lists"] + stats["wishlists"], stats
assert all(isinstance(value, int) for value in stats.values()), stats  # alleen aantallen
with db.connect() as con:
    ordinary = browser_for(con.execute("SELECT * FROM users WHERE username='Piet'").fetchone())
assert ordinary.get("/api/stats").status_code == 403
assert web.test_client().get("/api/stats").status_code == 401
assert 'data-page="stats"' not in ordinary.get("/").get_data(as_text=True)
print("zelf aanmelden en delen: geslaagd")
