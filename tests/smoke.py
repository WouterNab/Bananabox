"""Rooktest die in de draaiende app-container wordt uitgevoerd."""
import io
import http.cookiejar
import json
import os
import re
import urllib.parse
import urllib.request

from PIL import Image

import excel

BASE = "http://127.0.0.1:8000"
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(path, data=None, headers=None, method=None):
    request = urllib.request.Request(BASE + path, data=data, headers=headers or {}, method=method)
    with opener.open(request, timeout=30) as response:
        return response.read()


csrf = re.search(rb'name="csrf" value="(\w+)"', call("/login")).group(1).decode()
page = call("/login", urllib.parse.urlencode({
    "csrf": csrf, "username": os.environ["ADMIN_USER"],
    "password": os.environ["ADMIN_PASSWORD"]}).encode()).decode()
token = re.search(r'name="csrf" content="(\w+)"', page).group(1)

game = {f: None for _, f in excel.COLUMNS}
game.update(platform="PS2", title="Testgame", players=2, features=["VR"])
workbook = excel.write_workbook([game]).read()
body = (b'--x\r\nContent-Disposition: form-data; name="file"; filename="t.xlsx"\r\n\r\n'
        + workbook + b"\r\n--x--\r\n")
result = json.loads(call("/api/import", body, {
    "X-CSRF-Token": token, "Content-Type": "multipart/form-data; boundary=x"}))
assert result["imported"] == 1, result

games = json.loads(call("/api/games"))
assert games[0]["title"] == "Testgame" and games[0]["features"] == ["VR"], games
out = io.BytesIO()
Image.new("RGB", (30, 40), "olive").save(out, "JPEG")
cover = out.getvalue()
call(f"/api/games/{games[0]['id']}/cover", cover, {"X-CSRF-Token": token}, "PUT")
assert call(f"/api/games/{games[0]['id']}/cover").startswith(b"\xff\xd8\xff")
assert call("/api/export")[:2] == b"PK"
call("/api/preferences", b'{"covers": false}',
     {"X-CSRF-Token": token, "Content-Type": "application/json"}, "PUT")
assert b'data-covers="0"' in call("/")
print("Rooktest geslaagd")
