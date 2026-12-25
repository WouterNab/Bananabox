"""Vergelijkt een Excelbestand met de huidige collectie."""
import hashlib
import json

import excel

FIELDS = [f for _, f in excel.COLUMNS]
LABELS = {field: label for label, field in excel.COLUMNS}


def _tight(text):
    return "".join(c for c in (text or "").lower() if c.isalnum()) or (text or "")


def _merge(old, new, present):
    """De nieuwe versie van een game. Kolommen die niet in het bestand staan blijven zoals ze waren."""
    merged = {f: (new[f] if f in present else old[f]) for f in FIELDS}
    merged["features"] = [f for f in excel.FEATURES
                          if f in (new["features"] if f in present else old["features"])]
    return merged


def _changes(old, merged):
    result = []
    for field in FIELDS + ["features"]:
        a, b = old[field], merged[field]
        if field == "features":
            a, b = [f for f in excel.FEATURES if f in a], b
            a, b = ", ".join(a), ", ".join(b)
        if a != b:
            if field == "playing":
                a, b = ("Ja" if a else "Nee"), ("Ja" if b else "Nee")
            result.append({"field": "Kenmerken" if field == "features" else LABELS[field],
                           "old": "" if a is None else str(a), "new": "" if b is None else str(b)})
    return result


def compare(current, incoming, present):
    """current: games uit de database (met 'id'); incoming: games uit het bestand.

    Koppelt eerst op platform + titel + editie, daarna op platform + titel.
    Bij dubbele exemplaren krijgt elke regel het meest gelijkende exemplaar.
    """
    free_old = {g["id"]: g for g in current}
    free_new = dict(enumerate(incoming))
    pairs = []
    keys = [lambda g: (_tight(g["platform"]), _tight(g["title"]), _tight(g["edition"])),
            lambda g: (_tight(g["platform"]), _tight(g["title"]))]
    for key in keys:
        buckets = {}
        for game_id, game in free_old.items():
            buckets.setdefault(key(game), []).append(game_id)
        # Eerst alle exact gelijke regels, daarna de best passende.
        for exact_only in (True, False):
            for index in list(free_new):
                new = free_new[index]
                candidates = buckets.get(key(new), [])
                if not candidates:
                    continue
                scored = [(len(_changes(free_old[i], _merge(free_old[i], new, present))), i)
                          for i in candidates]
                score, best = min(scored)
                if exact_only and score:
                    continue
                candidates.remove(best)
                pairs.append((free_old.pop(best), free_new.pop(index)))

    changed, same = [], 0
    for old, new in pairs:
        merged = _merge(old, new, present)
        changes = _changes(old, merged)
        if changes:
            changed.append({"id": old["id"], "game": merged, "changes": changes,
                            "title": old["title"], "platform": old["platform"]})
        else:
            same += 1
    return {"changed": sorted(changed, key=lambda c: (c["title"].lower(), c["id"])),
            "new": [{"index": i, "game": g} for i, g in free_new.items()],
            "removed": sorted(free_old.values(), key=lambda g: (g["title"].lower(), g["id"])),
            "same": same}


def fingerprint(current, content):
    """Verandert als de collectie of het bestand na de controle is aangepast."""
    digest = hashlib.sha256(content)
    for game in sorted(current, key=lambda g: g["id"]):
        digest.update(json.dumps(game, sort_keys=True, default=str).encode())
    return digest.hexdigest()
