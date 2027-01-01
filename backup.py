"""Volledige back-up van je eigen verzameling (gegevens en foto's) en het terugzetten ervan.

Het bestand is een zip met data.json en de foto's in img/. Terugzetten vervangt de inhoud
van je lijsten met dezelfde naam; andere lijsten, accounts en delen blijven zoals ze zijn.
"""
import datetime as dt
import io
import json
import re
import tempfile
import time
import zipfile

from flask import abort, g, jsonify, request, send_file

import db
import excel
import games
import hardware
import info
import lists
from web import floats, login_required

FORMAT = 1
MAX_UPLOAD = 600 * 1024 * 1024
MAX_UNPACKED = 1024 * 1024 * 1024
MAX_DATA = 60 * 1024 * 1024
MAX_IMAGE = 1_500_000
MAX_SIDE = 4000
MAX_ROWS = excel.MAX_ROWS


# ---------- maken ----------
def _plain(value):
    if isinstance(value, (dt.date, dt.datetime)):
        return value.isoformat()
    return float(value) if type(value).__name__ == "Decimal" else value


def _rows(con, query, params):
    return [{k: _plain(v) for k, v in row.items()} for row in con.execute(query, params).fetchall()]


def write(con, owner_id, stream):
    mine = "SELECT id FROM lists WHERE owner_id=%s"
    data = {
        "app": "bananabox", "version": FORMAT, "made": dt.date.today().isoformat(),
        "lists": _rows(con, "SELECT id, name, kind FROM lists WHERE owner_id=%s ORDER BY id", (owner_id,)),
        "games": _rows(con, "SELECT games.*, p.price AS auto_price, p.listings AS auto_listings, "
                            "p.checked AS auto_checked FROM games LEFT JOIN game_prices p "
                            f"ON p.game_id = games.id WHERE list_id IN ({mine}) ORDER BY id", (owner_id,)),
        "hardware": _rows(con, f"SELECT * FROM hardware WHERE list_id IN ({mine}) ORDER BY id", (owner_id,)),
        "wishes": _rows(con, f"SELECT * FROM list_items WHERE list_id IN ({mine}) "
                             "AND game_id IS NULL ORDER BY id", (owner_id,)),
        "links": _rows(con, f"SELECT list_id, game_id FROM list_items WHERE list_id IN ({mine}) "
                            "AND game_id IS NOT NULL", (owner_id,)),
    }
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        number = 0
        # (soort, tabel met foto's, sleutel, tabel met informatie)
        for part, images, key, extra in (("games", "covers", "game_id", "game_info"),
                                         ("hardware", "hardware_images", "hardware_id", None),
                                         ("wishes", "item_images", "item_id", "item_info")):
            byid = {row["id"]: row for row in data[part]}
            ids = list(byid)
            for start in range(0, len(ids), 50):  # per stapel, zodat het geheugen klein blijft
                batch = ids[start:start + 50]
                marks = ",".join(["%s"] * len(batch))
                for row in con.execute(f"SELECT * FROM {images} WHERE {key} IN ({marks})", batch).fetchall():
                    name = f"img/{number}"
                    number += 1
                    # Foto's zijn al gecomprimeerd.
                    archive.writestr(name, bytes(row["image"]), compress_type=zipfile.ZIP_STORED)
                    byid[row[key]]["image"] = name
                    if row.get("credit"):
                        byid[row[key]]["credit"] = row["credit"]
                if extra:
                    for row in con.execute(f"SELECT * FROM {extra} WHERE {key} IN ({marks})", batch).fetchall():
                        byid[row[key]]["info"] = row["data"]
                        byid[row[key]]["info_fetched"] = row["fetched"]
        archive.writestr("data.json", json.dumps(data, ensure_ascii=False))


# ---------- terugzetten ----------
class Broken(ValueError):
    pass


def _number(value):
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _image(archive, row):
    """De foto bij een regel, alleen als het echt een redelijke JPEG of PNG is."""
    from PIL import Image

    name = str(row.get("image") or "")
    if not re.fullmatch(r"img/\d{1,7}", name):
        return None
    try:
        with archive.open(name) as part:
            data = part.read(MAX_IMAGE + 1)
        if len(data) > MAX_IMAGE:
            return None
        picture = Image.open(io.BytesIO(data), formats=("JPEG", "PNG"))
        return data if max(picture.size) <= MAX_SIDE else None
    except (KeyError, OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None


def _info(row):
    """Opgehaalde game-informatie, alleen met velden in de verwachte vorm."""
    try:
        raw = json.loads(row.get("info") or "")
        fetched = int(row.get("info_fetched") or 0)
    except (TypeError, ValueError, OverflowError):
        return None
    if not isinstance(raw, dict) or len(row["info"]) > 20_000:
        return None

    def text(value):
        return value[:5000] if isinstance(value, str) else None

    def texts(value):
        return [v[:200] for v in value if isinstance(v, str)][:20] if isinstance(value, list) else []

    def whole(value):
        return value if _number(value) is not None and 0 <= value < 10**9 else None

    def day(value):
        return value if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value) else None

    def code(value, pattern):
        return value if isinstance(value, str) and re.fullmatch(pattern, value) else None

    beat, critic = raw.get("time"), raw.get("metacritic")
    dates = raw.get("dates") if isinstance(raw.get("dates"), dict) else {}
    clean = {k: text(raw.get(k)) for k in ("name", "summary", "age", "for")}
    clean.update({k: texts(raw.get(k)) for k in ("genres", "modes", "publisher", "developer", "similar")})
    clean.update(
        igdb_id=whole(raw.get("igdb_id")), released=day(raw.get("released")),
        critics=whole(raw.get("critics")), critics_count=whole(raw.get("critics_count")),
        found=bool(raw.get("found")), chosen=bool(raw.get("chosen")) and whole(raw.get("igdb_id")) is not None,
        video=code(raw.get("video"), r"[\w-]{6,20}"),
        screenshots=[s for s in texts(raw.get("screenshots")) if re.fullmatch(r"[a-z0-9]{2,40}", s)][:4],
        time={k: whole(beat.get(k)) for k in ("hastily", "normally", "completely")}
        if isinstance(beat, dict) else None,
        metacritic={"score": whole(critic.get("score")), "slug": code(critic.get("slug"), r"[\w-]{1,200}")}
        if isinstance(critic, dict) else None,
        dates={k: day(v) for k, v in dates.items() if k.isdigit() and day(v)})
    return json.dumps(clean), max(0, min(fetched, int(time.time())))


def _load(archive):
    parts = archive.infolist()
    if len(parts) > 200_000 or sum(p.file_size for p in parts) > MAX_UNPACKED:
        raise Broken("Dit bestand is te groot.")
    try:
        with archive.open("data.json") as part:
            raw = part.read(MAX_DATA + 1)
        data = json.loads(raw) if len(raw) <= MAX_DATA else None
    except (KeyError, ValueError, RecursionError):
        data = None
    if not isinstance(data, dict) or data.get("app") != "bananabox":
        raise Broken("Dit is geen back-up van Bananabox.")
    if data.get("version") != FORMAT:
        raise Broken("Deze back-up is van een nieuwere versie. Werk de app eerst bij.")
    for key in ("lists", "games", "hardware", "wishes", "links"):
        rows = data.get(key)
        if not isinstance(rows, list) or len(rows) > MAX_ROWS or not all(isinstance(r, dict) for r in rows):
            raise Broken("Dit is geen back-up van Bananabox.")
    return data


def _lists(con, owner_id, data):
    """Koppelt elke lijst uit de back-up aan een eigen lijst en maakt die leeg."""
    own = con.execute("SELECT id, name, kind FROM lists WHERE owner_id=%s ORDER BY id", (owner_id,)).fetchall()
    found, taken = {}, set()
    for row in data["lists"]:
        kind, name = row.get("kind"), excel.clean_text("title", row.get("name"))
        old = _number(row.get("id"))
        if kind not in ("games", "hardware", "wishlist") or not name or old is None:
            continue
        name = name[:80]
        match = next((l["id"] for l in own if l["kind"] == kind and l["id"] not in taken
                      and (kind == "wishlist" or l["name"].lower() == name.lower())), None)
        if match is None:
            if kind == "wishlist":
                continue
            match = con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,%s,%s) RETURNING id",
                                (owner_id, name, kind)).fetchone()["id"]
        taken.add(match)
        found[old] = (match, kind)
    for list_id, _ in found.values():
        for table in ("games", "hardware", "list_items"):
            con.execute(f"DELETE FROM {table} WHERE list_id=%s", (list_id,))
    return found


def restore(con, owner_id, archive):
    data = _load(archive)
    mapping = _lists(con, owner_id, data)
    stamp = int(time.time() * 1000)
    counts = {"games": 0, "hardware": 0, "wishes": 0}

    def target(row, kind):
        found = mapping.get(_number(row.get("list_id")))
        return found[0] if found and found[1] == kind else None

    new_games = {}
    for row in data["games"]:
        list_id = target(row, "games")
        if not list_id:
            continue
        chosen = str(row.get("features") or "").split(",")
        game = games.clean_game({**row, "features": chosen})
        if not game["title"] or not game["platform"]:
            continue
        new = games.insert_game(con, game, {"owner_id": owner_id, "id": list_id})
        new_games[_number(row.get("id"))] = new
        counts["games"] += 1
        auto = excel.clean_money(row.get("auto_price"))
        if auto is not None:  # zo blijft een opgehaalde waarde ook na terugzetten bij te werken
            listings, checked = _number(row.get("auto_listings")), _number(row.get("auto_checked"))
            con.execute("INSERT INTO game_prices VALUES (%s,%s,%s,%s)",
                        (new, auto, min(max(listings or 0, 0), 1000), min(max(checked or 0, 0), 10**10)))
        image = _image(archive, row)
        if image:
            con.execute("INSERT INTO covers VALUES (%s,%s,%s)", (new, image, stamp))
        known = _info(row)
        if known:
            con.execute("INSERT INTO game_info VALUES (%s,%s,%s)", (new, *known))

    new_hardware, parents = {}, []
    for row in data["hardware"]:
        list_id = target(row, "hardware")
        item = {f: excel.clean_text(f, row.get(f)) for f in ("platform", "name", "color", "notes", "barcode")}
        if not list_id or not item["name"]:
            continue
        item["kind"] = row.get("kind") if row.get("kind") in hardware.KINDS else hardware.KINDS[-1]
        item["status"] = row.get("status") if row.get("status") in hardware.STATUSES else "Niet getest"
        item["quantity"] = excel.clean_players(row.get("quantity")) or 1
        for field in excel.MONEY_FIELDS:
            item[field] = excel.clean_money(row.get(field))
        item["loaned_to"] = excel.clean_text("loaned_to", row.get("loaned_to"))
        item["date_loaned"] = excel.loan_date(item["loaned_to"], row.get("date_loaned"))
        item.update(owner_id=owner_id, list_id=list_id)
        new = con.execute(f"INSERT INTO hardware ({','.join(item)}) VALUES "
                          f"({','.join(['%s'] * len(item))}) RETURNING id", list(item.values())).fetchone()["id"]
        new_hardware[_number(row.get("id"))] = (new, list_id)
        parents.append((new, list_id, _number(row.get("parent_id"))))
        counts["hardware"] += 1
        image = _image(archive, row)
        if image:
            credit = excel.clean_text("remarks", row.get("credit"))
            con.execute("INSERT INTO hardware_images VALUES (%s,%s,%s,%s)", (new, image, stamp, credit))
    for new, list_id, parent in parents:
        found = new_hardware.get(parent)
        if found and found[1] == list_id and found[0] != new:
            con.execute("UPDATE hardware SET parent_id=%s WHERE id=%s", (found[0], new))

    for row in data["wishes"]:
        list_id = target(row, "wishlist")
        if not list_id:
            continue
        item = lists.free_item(row, strict=False)
        if not item:
            continue
        item["list_id"], item["added_by"] = list_id, owner_id
        new = con.execute(f"INSERT INTO list_items ({','.join(item)}) VALUES "
                          f"({','.join(['%s'] * len(item))}) RETURNING id", list(item.values())).fetchone()["id"]
        counts["wishes"] += 1
        image = _image(archive, row)
        if image:
            credit = excel.clean_text("remarks", row.get("credit"))
            con.execute("INSERT INTO item_images VALUES (%s,%s,%s,%s)", (new, image, stamp, credit))
        known = _info(row)
        if known:
            con.execute("INSERT INTO item_info VALUES (%s,%s,%s)", (new, *known))

    for row in data["links"]:
        found = mapping.get(_number(row.get("list_id")))
        game_id = new_games.get(_number(row.get("game_id")))
        if found and found[1] == "games" and game_id:
            con.execute("INSERT INTO list_items (list_id, game_id, kind) VALUES (%s,%s,'Game') "
                        "ON CONFLICT DO NOTHING", (found[0], game_id))
    return counts


def register(app):
    @app.get("/api/backup")
    @login_required
    def backup_download():
        stream = tempfile.TemporaryFile()
        with db.connect() as con:
            write(con, g.user["id"], stream)
        stream.seek(0)
        return send_file(stream, mimetype="application/zip", as_attachment=True,
                         download_name=f"bananabox-backup-{dt.date.today().isoformat()}.zip")

    @app.post("/api/backup/restore")
    @login_required
    def backup_restore():
        request.max_content_length = MAX_UPLOAD  # een back-up met foto's is groter dan andere uploads
        upload = request.files.get("file")
        if not upload:
            abort(400, "Kies eerst een back-upbestand.")
        try:
            with zipfile.ZipFile(upload.stream) as archive, db.connect() as con:
                # Eén tegelijk, en alles of niets.
                con.execute("SELECT id FROM users WHERE id=%s FOR UPDATE", (g.user["id"],))
                counts = restore(con, g.user["id"], archive)
        except Broken as error:
            abort(400, str(error))
        except zipfile.BadZipFile:
            abort(400, "Dit is geen back-up van Bananabox.")
        return jsonify(counts)
