"""Waarde per game: de gemiddelde vraagprijs op eBay Nederland, op de achtergrond opgehaald.

eBay geeft via deze weg alleen lopende aanbiedingen, geen verkochte. Bananabox vult alleen een
lege waarde in, of een waarde die het zelf eerder invulde; wat je zelf intikte blijft staan.
Naar eBay gaan alleen titel, platform en streepjescode.
"""
import logging
import re
import threading
import time
import unicodedata

from flask import g, jsonify

import db
import ebay
import i18n
from web import login_required

AGAIN = 7 * 86400  # niet vaker dan eens per week dezelfde game
MINIMUM = 3  # minder aanbiedingen zegt te weinig
PAUSE = 0.2
log = logging.getLogger("gunicorn.error")
jobs = {}
_lock = threading.Lock()

# Hoe een platform in een advertentie kan heten.
NAMES = {
    "ps1": ("ps1", "psx", "playstation 1", "playstation one", "playstation"),
    "ps2": ("ps2", "playstation 2"), "ps3": ("ps3", "playstation 3"),
    "ps4": ("ps4", "playstation 4"), "ps5": ("ps5", "playstation 5"),
    "psvita": ("ps vita", "psvita", "playstation vita"), "psp": ("psp",),
    "switch": ("switch",), "switch2": ("switch 2",), "wiiu": ("wii u", "wiiu"), "wii": ("wii",),
    "ds": ("nintendo ds", "ds"), "3ds": ("3ds",), "n64": ("n64", "nintendo 64"),
    "gamecube": ("gamecube", "game cube"), "xbox": ("xbox",), "xbox360": ("xbox 360", "x360"),
    "xboxone": ("xbox one", "xbone"), "xboxseriesx": ("series x", "xbox series"), "pc": ("pc",),
}
# Los spul dat geen complete game is. Staat het woord in je titel, dan telt het niet.
JUNK = ("alleen hoesje", "hoesje zonder", "lege", "empty", "zonder game", "no game", "case only",
        "box only", "manual only", "alleen handleiding", "alleen doosje", "poster", "steelbook",
        "download code", "downloadcode", "account", "dlc", "soundtrack", "amiibo", "controller",
        "console", "bundel", "bundle", "lot", "guide", "strategy")
NUMBERS = {str(n) for n in range(2, 21)} | {"ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"}


def words(text):
    text = unicodedata.normalize("NFD", (text or "").lower().replace("'", "").replace("’", ""))
    return re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c)))


def has(phrase, listing):
    return f" {phrase} " in f" {' '.join(listing)} "


def on_platform(platform, listing):
    key = "".join(words(platform))
    names = NAMES.get(key, (" ".join(words(platform)),))
    if not any(has(n, listing) for n in names):
        return False
    # "Xbox 360" is geen Xbox, "Wii U" geen Wii.
    longer = {"xbox": ("xbox 360", "xbox one", "series x", "xbox series"), "wii": ("wii u",),
              "switch": ("switch 2",), "ps1": tuple(f"playstation {n}" for n in range(2, 6)) + ("playstation vita",)}
    return not any(has(n, listing) for n in longer.get(key, ()))


def fits(game, title, exact):
    """Hoort deze advertentie bij de game? exact: gevonden op streepjescode."""
    listing, wanted = words(title), words(game["title"])
    if any(has(j, listing) and not has(j, wanted) for j in JUNK):
        return False
    if exact:
        return True
    need = [w for w in wanted if w not in ("the", "of", "a", "de", "het")]
    if not need or not all(w in listing for w in need):
        return False
    last = need[-1]
    after = listing[len(listing) - listing[::-1].index(last):]
    if after and after[0] in NUMBERS:  # een vervolg, zoals "FIFA 2" bij "FIFA"
        return False
    return on_platform(game["platform"], listing)


def average(amounts):
    """Gemiddelde zonder de goedkoopste en duurste 20%, tegen uitschieters."""
    amounts = sorted(amounts)
    cut = len(amounts) // 5
    middle = amounts[cut:len(amounts) - cut]
    return round(sum(middle) / len(middle), 2)


def offers(token, game):
    """(gemiddelde of None, aantal aanbiedingen)."""
    searches = []
    code = game["barcode"] or ""
    if code.isdigit() and 8 <= len(code) <= 14:
        searches.append(({"gtin": code}, True))
    searches.append(({"q": f"{game['title']} {game['platform']}"[:100]}, False))
    most = 0
    for query, exact in searches:
        time.sleep(PAUSE)
        found = ebay.items(token, {**query, "category_ids": "139973", "limit": 50,
                                   "filter": "buyingOptions:{FIXED_PRICE}"})
        amounts = []
        for row in found["items"]:
            if row["currency"] == "EUR" and fits(game, row["title"], exact):
                try:
                    amount = float(row["price"])
                except ValueError:
                    continue
                if 0 < amount < 10_000:
                    amounts.append(amount)
        if len(amounts) >= MINIMUM:
            return average(amounts), len(amounts)
        most = max(most, len(amounts))
    return None, most


def todo(con, user_id):
    """Eigen games zonder waarde of met een eerder opgehaalde, die aan de beurt zijn."""
    return con.execute(
        "SELECT games.id, title, platform, barcode FROM games "
        "LEFT JOIN game_prices p ON p.game_id = games.id WHERE owner_id=%s "
        "AND (games.value IS NULL OR games.value = p.price) "
        "AND (p.checked IS NULL OR p.checked < %s) ORDER BY games.id",
        (user_id, int(time.time()) - AGAIN)).fetchall()


def store(con, game_id, price, listings):
    now = int(time.time())
    if price is not None:
        # Alleen als de waarde leeg is of nog de vorige van eBay; nooit over eigen invoer heen.
        con.execute("UPDATE games SET value=%s WHERE id=%s AND (value IS NULL OR value = "
                    "(SELECT price FROM game_prices WHERE game_id=%s))", (price, game_id, game_id))
    con.execute(
        "INSERT INTO game_prices (game_id, price, listings, checked) VALUES (%s,%s,%s,%s) "
        "ON CONFLICT (game_id) DO UPDATE SET checked=EXCLUDED.checked, "
        "price=COALESCE(EXCLUDED.price, game_prices.price), "
        "listings=CASE WHEN EXCLUDED.price IS NULL THEN game_prices.listings ELSE EXCLUDED.listings END",
        (game_id, price, listings, now))


def status(user_id):
    job = jobs.get(user_id) or {"running": False, "done": 0, "total": 0, "found": 0, "error": None}
    with db.connect() as con:
        waiting = len(todo(con, user_id))
    return {k: v for k, v in job.items() if k != "stop"} | {
        "configured": all(ebay.keys()), "waiting": waiting, "error": i18n.message(job["error"])}


def start(user_id):
    with _lock:
        if jobs.get(user_id, {}).get("running"):
            return
        jobs[user_id] = {"running": True, "stop": False, "done": 0, "total": 0,
                         "found": 0, "error": None}
    threading.Thread(target=_run, args=(user_id, jobs[user_id]), daemon=True).start()


def _run(user_id, job):
    try:
        with db.connect() as con:
            games = todo(con, user_id)
        job["total"] = len(games)
        token, since, known = ebay.token(), time.time(), {}
        for game in games:
            if job["stop"]:
                break
            if time.time() - since > 3600:  # een toegangsbewijs is twee uur geldig
                token, since = ebay.token(), time.time()
            key = (game["title"].lower(), game["platform"], game["barcode"])
            if key not in known:  # dubbele exemplaren maar één keer opzoeken
                known[key] = offers(token, game)
            with db.connect() as con:
                store(con, game["id"], *known[key])
            job["found"] += known[key][0] is not None
            job["done"] += 1
    except ebay.Failed as error:
        job["error"] = str(error)
    except Exception:
        log.exception("Prijzen ophalen mislukt")
        job["error"] = "Ophalen is gestopt door een fout. Zie het logboek."
    finally:
        job["running"] = False


def register(app):
    @app.get("/api/prices/status")
    @login_required
    def price_status():
        return jsonify(status(g.user["id"]))

    @app.post("/api/prices/fetch")
    @login_required
    def price_fetch():
        if all(ebay.keys()):
            start(g.user["id"])
        return jsonify(status(g.user["id"]))

    @app.post("/api/prices/stop")
    @login_required
    def price_stop():
        if g.user["id"] in jobs:
            jobs[g.user["id"]]["stop"] = True
        return jsonify(ok=True)
