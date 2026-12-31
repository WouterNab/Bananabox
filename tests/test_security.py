"""Aanvallen die niet mogen lukken: andermans gegevens, code in invoer en te grote bestanden."""
import io
import re
import zipfile

import openpyxl
from werkzeug.security import generate_password_hash

import app
import db
import excel

web = app.create_app()
with db.connect() as con:
    con.execute("DELETE FROM lists")
    con.execute("DELETE FROM users WHERE NOT is_admin")
    admin = con.execute("SELECT * FROM users ORDER BY id LIMIT 1").fetchone()
    con.execute("INSERT INTO users (username, password_hash) VALUES ('indringer', %s)",
                (generate_password_hash("wachtwoord123"),))
    other = con.execute("SELECT * FROM users WHERE username='indringer'").fetchone()


def browser_for(user):
    browser = web.test_client()
    with browser.session_transaction() as session:
        session.update(uid=user["id"], sv=user["session_version"], csrf="c")
    return browser


boss, evil, H = browser_for(admin), browser_for(other), {"X-CSRF-Token": "c"}

# 1. Code en SQL in een titel blijven gewone tekst.
NASTY = ['<script>alert(1)</script>', "x'); DROP TABLE games;--", '=HYPERLINK("http://kwaad","klik")']
ids = [boss.post("/api/games", json={"title": t, "platform": "PS2", "location": "Kluis"},
                 headers=H).get_json()["id"] for t in NASTY]
assert sorted(g["title"] for g in boss.get("/api/games").get_json()) == sorted(NASTY)
export = openpyxl.load_workbook(io.BytesIO(boss.get("/api/export").data))
cells = [c for row in export.worksheets[0].iter_rows() for c in row if c.value in NASTY]
assert len(cells) == 3 and all(c.data_type == "s" for c in cells), "formule in export"
assert "<script>alert" not in boss.get("/overzicht").get_data(as_text=True)

# 2. Een andere gebruiker komt nergens bij.
target = f"/api/games/{ids[0]}"
mine = boss.get("/api/lists").get_json()["lists"]
list_id = next(x["id"] for x in mine if x["kind"] == "games")
assert evil.get("/api/games").get_json() == []
for response in (
        evil.put(target, json={"title": "weg", "platform": "PS2"}, headers=H),
        evil.patch(target, json={"changes": {"location": "a"}, "base": {}}, headers=H),
        evil.delete(target, headers=H), evil.get(target + "/cover"),
        evil.get(target + "/info"),
        evil.get(f"/api/games?list={list_id}"), evil.get(f"/api/export?list={list_id}"),
        evil.post("/api/games/bulk", json={"ids": ids, "changes": {"location": "a"}}, headers=H),
        evil.post("/api/games", json={"title": "a", "platform": "b", "list_id": list_id}, headers=H),
        evil.post(f"/api/lists/{list_id}/shares", json={"who": "indringer", "role": "edit"}, headers=H),
        evil.delete(f"/api/lists/{list_id}", headers=H)):
    assert response.status_code in (403, 404), (response.request.path, response.status_code)
assert evil.get("/api/users").status_code == 403
assert len(boss.get("/api/games").get_json()) == 3

# 3. Zonder het geheime kenmerk van de pagina gebeurt er niets (CSRF).
for method in (boss.post, boss.put, boss.patch, boss.delete):
    assert method(target, json={}).status_code in (400, 405)
assert web.test_client().get("/api/games").status_code == 401


# 4. Een klein bestand dat uitgepakt enorm is wordt geweigerd.
def workbook(extra):
    wb = openpyxl.Workbook()
    wb.active.append(["Platform", "Title"])
    plain, out = io.BytesIO(), io.BytesIO()
    wb.save(plain)
    with zipfile.ZipFile(plain) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for name in src.namelist():
            data = src.read(name)
            if name == "xl/worksheets/sheet1.xml":
                data = re.sub(rb"<dimension[^>]*/>", b"", data)
                data = data.replace(b"</sheetData>", extra + b"</sheetData>")
            new.writestr(name, data)
    out.seek(0)
    return out


row = b'<row><c t="inlineStr"><is><t>PS2</t></is></c><c t="inlineStr"><is><t>a</t></is></c></row>'
for bad, message in ((workbook(b" " * (excel.MAX_UNPACKED + 1)), "te groot"),
                     (workbook(row * (excel.MAX_ROWS + 1)), "meer dan"),
                     (workbook(b'<row r="1000000"><c/></row>'), "meer dan")):
    response = boss.post("/api/import/preview", data={"file": (bad, "a.xlsx")}, headers=H,
                         content_type="multipart/form-data")
    assert response.status_code == 400 and message in response.get_json()["error"], response.data
assert openpyxl.DEFUSEDXML, "defusedxml ontbreekt"

# 5. Na te veel foute wachtwoorden gaat de deur even dicht.
login = web.test_client()
login.get("/login")
with login.session_transaction() as session:
    token = session["csrf"]
for _ in range(9):
    page = login.post("/login", data={"username": "indringer", "password": "fout", "csrf": token})
assert "Te veel pogingen" in page.get_data(as_text=True)


def attempt(name, address, peer="172.18.0.2"):
    return login.post("/login", data={"username": name, "password": "fout", "csrf": token},
                      headers={"X-Forwarded-For": address}, environ_base={"REMOTE_ADDR": peer}
                      ).get_data(as_text=True)


# Achter een proxy telt het adres van de bezoeker: een vreemde sluit jou niet buiten.
for _ in range(9):
    reply = attempt("baas", "203.0.113.5")
assert "Te veel pogingen" in reply
assert "Te veel pogingen" not in attempt("baas", "198.51.100.7")
# Van buiten zelf een adres opgeven helpt niet, en steeds een andere naam ook niet.
for number in range(31):
    reply = attempt(f"naam{number}", f"10.0.0.{number}", peer="93.184.216.34")
assert "Te veel pogingen" in reply

# 6. Foto's: echte JPEG, niet te groot in pixels, en zonder locatiegegevens bewaard.
from PIL import Image  # noqa: E402


def jpeg(width, height, **extra):
    out = io.BytesIO()
    Image.new("RGB", (width, height), "teal").save(out, "JPEG", **extra)
    return out.getvalue()


game = boss.post("/api/games", json={"title": "Foto", "platform": "PS2"}, headers=H).get_json()
cover = f"/api/games/{game['id']}/cover"
for bad in (b"\xff\xd8\xff" + b"x" * 60, jpeg(2001, 10), jpeg(9000, 9000)):
    assert boss.put(cover, data=bad, headers=H).status_code == 400
exif = Image.Exif()
exif[0x010F] = "GeheimeCamera"
assert boss.put(cover, data=jpeg(300, 400, exif=exif), headers=H).status_code == 200
assert b"GeheimeCamera" not in boss.get(cover).data

with db.connect() as con:
    con.execute("DELETE FROM games")
    con.execute("DELETE FROM users WHERE NOT is_admin")
print("beveiliging: geslaagd")
