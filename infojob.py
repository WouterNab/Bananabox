"""Haalt op de achtergrond game-informatie op. Eén taak per gebruiker."""
import json
import logging
import threading

import db
import i18n
import igdb
import info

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


def _run(user_id, job):
    try:
        with db.connect() as con:
            games = con.execute(
                "SELECT games.id, title, platform, game_info.data, game_info.fetched FROM games "
                "LEFT JOIN game_info ON game_info.game_id = games.id "
                "WHERE owner_id=%s ORDER BY games.id", (user_id,)).fetchall()
        todo, known = [], {}  # dubbele exemplaren maar één keer opzoeken
        for game in games:
            data = json.loads(game["data"]) if game["data"] else None
            if data and data.get("for") != info.key_for(game):
                data = None
            if data and info.fresh(data, game["fetched"]):
                known[info.key_for(game)] = (data, game["fetched"])
            else:
                todo.append((game, data))
        job["total"] = len(todo)
        for game, cached in todo:
            if job["stop"]:
                break
            key = info.key_for(game)
            if key not in known:
                known[key] = (info.refresh(game, cached), None)
            data, fetched = known[key]
            info.store(game["id"], data, fetched)
            job["found"] += data["found"]
            job["done"] += 1
    except igdb.IgdbError as error:
        job["error"] = str(error)
    except Exception:
        log.exception("Game-informatie ophalen mislukt")
        job["error"] = "Ophalen is gestopt door een fout. Zie het logboek."
    finally:
        job["running"] = False
