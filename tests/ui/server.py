"""Testserver: de echte app met nagebootste diensten (IGDB, Google, streepjescode lezen)."""
import base64
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
os.environ.update(IGDB_CLIENT_ID="t", IGDB_CLIENT_SECRET="t", RAWG_API_KEY="t")

from flask import redirect, request  # noqa: E402

import app  # noqa: E402
import barcode  # noqa: E402
import google_login  # noqa: E402
import igdb  # noqa: E402

GAME = {"name": "Assassin's Creed IV: Black Flag", "summary": "Een piratenavontuur in de Caribische Zee. " * 3,
        "first_release_date": 1383000000, "genres": [{"name": "Adventure"}],
        "game_modes": [{"name": "Single player"}, {"name": "Multiplayer"}],
        "involved_companies": [{"company": {"name": "Ubisoft"}, "publisher": True},
                               {"company": {"name": "Ubisoft Montreal"}, "developer": True}],
        "videos": [{"video_id": "abcdefg1234"}], "screenshots": [{"image_id": "sc1abc"}, {"image_id": "sc2abc"}], "similar_games": [{"name": "Sea of Thieves"}]}


def fake_igdb(url, data=None, headers=None):
    if "rawg" in url:
        return json.dumps({"results": [{"name": GAME["name"], "metacritic": 88}]}).encode()
    if "token" in url:
        return json.dumps({"access_token": "t", "expires_in": 3600}).encode()
    query = data.decode()
    if url.endswith("game_time_to_beats"):
        return json.dumps([{"hastily": 82800, "normally": 108000, "completely": 216000}]).encode()
    if "age_ratings" in query:
        return json.dumps([{"age_ratings": [{"organization": {"name": "PEGI"},
                                             "rating_category": {"rating": "Eighteen"}}]}]).encode()
    if query.startswith("search"):
        title = query.split('"')[1]
        if title.startswith("Toekomst"):  # een game die nog moet verschijnen
            return json.dumps([{"id": 3, "name": title}]).encode()
        return json.dumps([{"id": 1, "name": title, "first_release_date": 1383000000},
                           {"id": 2, "name": GAME["name"] + " - een hele lange andere titel"}]).encode()
    if "where id = 3;" in query:
        return json.dumps([dict(GAME, name="Toekomstspel", first_release_date=int(time.time()) + 90 * 86400)]).encode()
    return json.dumps([GAME]).encode()


igdb._http = fake_igdb
barcode.read = lambda data: "4006381333931"

# Inloggen met Google zonder Google: de "Google-pagina" stuurt meteen terug.
nonce = {}
if os.environ.get("GOOGLE_CLIENT_ID"):
    google_login.AUTH_URL = os.environ["PUBLIC_URL"] + "/fakegoogle"

    def fake_token(code):
        body = {"iss": "https://accounts.google.com", "aud": os.environ["GOOGLE_CLIENT_ID"],
                "exp": time.time() + 60, "nonce": nonce["value"], "sub": "77",
                "email": "sanne@gmail.com", "email_verified": True}
        return "k." + base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=") + ".h"

    google_login._token = fake_token

web = app.create_app()


@web.get("/fakegoogle")
def fake_google():
    nonce["value"] = request.args["nonce"]
    return redirect("/auth/google/callback?code=x&state=" + request.args["state"])


web.run(port=8000, threaded=True)
