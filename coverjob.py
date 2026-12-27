"""Haalt op de achtergrond ontbrekende covers op. Eén taak per gebruiker."""
import logging
import threading
import time

import db
import i18n
import igdb

log = logging.getLogger("gunicorn.error")
jobs = {}
_lock = threading.Lock()


def status(user_id):
    job = jobs.get(user_id) or {"running": False, "done": 0, "total": 0,
                                "found": 0, "error": None}
    return {k: v for k, v in job.items() if k != "stop"} | {"configured": igdb.configured(),
                                                             "error": i18n.message(job["error"])}


def stop(user_id):
    if user_id in jobs:
        jobs[user_id]["stop"] = True


def start(user_id):
    with _lock:
        if jobs.get(user_id, {}).get("running"):
            return
        jobs[user_id] = {"running": True, "stop": False, "done": 0, "total": 0,
                         "found": 0, "error": None}
    threading.Thread(target=_run, args=(user_id, jobs[user_id]), daemon=True).start()


def save(con, game_id, image, overwrite):
    action = ("DO UPDATE SET image=EXCLUDED.image, version=EXCLUDED.version"
              if overwrite else "DO NOTHING")
    con.execute(f"INSERT INTO covers VALUES (%s,%s,%s) ON CONFLICT (game_id) {action}",
                (game_id, image, int(time.time() * 1000)))


def _run(user_id, job):
    try:
        with db.connect() as con:
            games = con.execute(
                "SELECT games.id, title, platform FROM games "
                "LEFT JOIN covers ON covers.game_id = games.id "
                "WHERE owner_id=%s AND covers.game_id IS NULL ORDER BY games.id",
                (user_id,)).fetchall()
        job["total"] = len(games)
        found_before = {}  # dubbele exemplaren maar één keer opzoeken
        for game in games:
            if job["stop"]:
                break
            key = (igdb.tight(game["title"]), game["platform"])
            if key not in found_before:
                image_id = igdb.best_match(game["title"], game["platform"])
                found_before[key] = igdb.download(image_id) if image_id else None
            if found_before[key]:
                with db.connect() as con:
                    # De game kan intussen verwijderd zijn.
                    if con.execute("SELECT 1 FROM games WHERE id=%s AND owner_id=%s FOR UPDATE",
                                   (game["id"], user_id)).fetchone():
                        save(con, game["id"], found_before[key], overwrite=False)
                        job["found"] += 1
            job["done"] += 1
    except igdb.IgdbError as error:
        job["error"] = str(error)
    except Exception:
        log.exception("Covers ophalen mislukt")
        job["error"] = "Covers ophalen is gestopt door een fout. Zie het logboek."
    finally:
        job["running"] = False
