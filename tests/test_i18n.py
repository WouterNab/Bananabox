"""Elke zichtbare tekst heeft een Engelse vertaling, en de taalkeuze werkt."""
import ast
import json
import pathlib
import re

ROOT = pathlib.Path(".")  # de map van de app (in de container /app)
english = json.loads((ROOT / "lang" / "en.json").read_text(encoding="utf-8"))
STRING = r'\(\s*("(?:[^"\\]|\\.)*")'

# 1. Alle sleutels uit de schermen en scripts staan in de woordenlijst.
used = []
for folder, pattern in (("static", r"\b_t" + STRING), ("templates", r"\b_" + STRING)):
    for path in (ROOT / folder).glob("*.js" if folder == "static" else "*.html"):
        used += [(path.name, json.loads(m)) for m in re.findall(pattern, path.read_text("utf-8"))]
missing = [u for u in used if u[1] not in english]
assert len(used) > 500 and not missing, missing

# 2. Foutmeldingen uit de server ook.
for path in ROOT.glob("*.py"):
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        arg = {"abort": 1, "t": 0, "ValueError": 0, "LoginError": 0}.get(name)
        if arg is None or len(node.args) <= arg:
            continue
        value = node.args[arg]
        if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value[:1].isupper():  # kleine letter: intern
            assert value.value in english, (path.name, value.value)

# 3. Dezelfde plaatshouders in beide talen.
for key, value in english.items():
    assert sorted(re.findall(r"\{\d\}", key)) == sorted(re.findall(r"\{\d\}", value)), (key, value)

# 4. Geen losse tekst in de schermen die niet door _() gaat.
KEEP = {"Bananabox", "Nederlands", "English", "Taal / Language", "IGDB", "eBay", "PriceCharting", "PEGI", "Marktplaats"}
TOKEN = r"""\{%.*?%\}|\{\{.*?\}\}|<!--.*?-->|<!doctype[^>]*>|<(?:\{%.*?%\}|\{\{.*?\}\}|"[^"]*"|[^<>"{])*>"""
for path in (ROOT / "templates").glob("*.html"):
    for text in re.split(TOKEN, path.read_text("utf-8"), flags=re.S):
        text = text.strip()
        assert text in KEEP or not re.search(r"[A-Za-z]{2}", text), (path.name, text)

from werkzeug.security import generate_password_hash  # noqa: E402

import app as application  # noqa: E402
import db  # noqa: E402
import i18n  # noqa: E402

flask_app = application.create_app()
client = flask_app.test_client()


def token(html):
    return re.search(r'name="csrf" (?:content|value)="([0-9a-f]+)"', html).group(1)


# Inlogscherm volgt de browser.
page = client.get("/login", headers={"Accept-Language": "en-US,en;q=0.9"}).get_data(as_text=True)
assert 'lang="en"' in page and "Password" in page and "Wachtwoord" not in page
page = client.get("/login", headers={"Accept-Language": "nl-NL"}).get_data(as_text=True)
assert 'lang="nl"' in page and "Wachtwoord" in page
page = client.get("/login", headers={"Accept-Language": "de-DE"}).get_data(as_text=True)
assert 'lang="en"' in page

with db.connect() as con:  # een nieuwe gebruiker heeft nog niets gekozen
    con.execute("DELETE FROM users WHERE username='taal'")
    con.execute("INSERT INTO users (username, password_hash) VALUES ('taal', %s)",
                (generate_password_hash("wachtwoord123"),))
page = client.get("/login", headers={"Accept-Language": "en"}).get_data(as_text=True)
r = client.post("/login", data={"csrf": token(page), "username": "taal", "password": "fout-fout"},
                headers={"Accept-Language": "en"})
assert "Wrong username or password." in r.get_data(as_text=True)
client.post("/login", data={"csrf": token(page), "username": "taal", "password": "wachtwoord123"})
home = client.get("/", headers={"Accept-Language": "nl"}).get_data(as_text=True)
assert 'lang="nl"' in home and 'id="i18n"' not in home
csrf = {"X-CSRF-Token": token(home)}

# Kiezen wint van de browser.
assert client.put("/api/preferences/language", json={"lang": "xx"}, headers=csrf).status_code == 400
assert client.put("/api/preferences/language", json={"lang": "en"}, headers=csrf).status_code == 200
home = client.get("/", headers={"Accept-Language": "nl"}).get_data(as_text=True)
assert 'lang="en"' in home and 'id="i18n"' in home and ">Collection<" in home
assert '<option value="Werkt">Works</option>' in home, "opgeslagen waarde blijft Nederlands"
r = client.post("/api/games", json={}, headers=csrf)
assert r.get_json()["error"] == "Title and platform are required.", r.get_json()
names = [x["name"] for x in client.get("/api/lists").get_json()["lists"]]
assert "My collection" in names, "standaardlijsten in de eigen taal: " + str(names)
overview = client.get("/overzicht").get_data(as_text=True)
assert "Insurance overview" in overview and "Verzekering" not in overview

with flask_app.test_request_context():
    from flask import g
    g.lang = "en"
    assert i18n.message("Rij 3: datum 'x' niet herkend") == "Row 3: date 'x' not recognised"
    assert i18n.original("Works") == "Werkt" and i18n.original("Werkt") == "Werkt"
assert i18n.t("Onbekend") == "Onbekend"
print("meertalig: geslaagd")
