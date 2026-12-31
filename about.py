"""Welke versie draait er, en is er op GitHub al een nieuwere gepubliceerd?"""
import json
import os
import time
import urllib.request

from flask import g, jsonify

REPO = "https://github.com/WouterNab/Bananabox"
# Laatste geslaagde bouw van de hoofdtak: pas dan staat de image klaar.
LATEST = ("https://api.github.com/repos/WouterNab/Bananabox/actions/workflows/docker.yml/runs"
          "?branch=main&status=success&per_page=1")
_known = {"at": 0, "sha": None}


def latest_sha():
    """Een uur onthouden (mislukt: vijf minuten); GitHub staat maar 60 vragen per uur toe."""
    if time.time() - _known["at"] > (3600 if _known["sha"] else 300):
        sha = None
        try:
            request = urllib.request.Request(LATEST, headers={"User-Agent": "Bananabox"})
            with urllib.request.urlopen(request, timeout=8) as reply:
                sha = str(json.load(reply)["workflow_runs"][0]["head_sha"])
        except (OSError, ValueError, KeyError, IndexError, TypeError):
            pass
        _known.update(at=time.time(), sha=sha)
    return _known["sha"]


def register(app, login_required):
    @app.get("/api/about")
    @login_required
    def about():
        # Ingevuld bij het bouwen van de image; zelf gebouwd blijven ze leeg.
        sha = os.environ.get("APP_SHA", "")
        newer = None
        if g.user["is_admin"] and sha:  # alleen de beheerder kan bijwerken
            latest = latest_sha()
            newer = latest != sha if latest else None
        return jsonify(version=os.environ.get("APP_DATE", "").replace("-", "."), commit=sha[:7],
                       built=os.environ.get("APP_BUILT", ""), newer=newer, repo=REPO)
