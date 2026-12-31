"""Herkent een foto van de voorkant aan het plaatje zelf, met de covers die er al zijn.

OpenCV zoekt kenmerkende punten (hoeken, randen van letters) en kijkt of die in de foto
in dezelfde onderlinge ligging voorkomen. Scheef, gedraaid of kleiner maakt dan niet uit.
"""
import threading

MIN_MATCHES = 12  # punten die onder één perspectief kloppen; minder is toeval
CANDIDATES = 60
SURE = 30  # zoveel kloppende punten is geen toeval meer
_cache = {}  # game_id -> (versie, punten, beschrijvingen)
_lock = threading.Lock()


def _features(data, size, count):
    import cv2
    import numpy as np

    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None, None
    scale = size / max(image.shape)
    image = cv2.resize(image, None, fx=scale, fy=scale,
                       interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    points, described = cv2.ORB_create(nfeatures=count, fastThreshold=10).detectAndCompute(image, None)
    if described is None:
        return None, None
    return np.float32([p.pt for p in points]), described


def _load(con, owner_id):
    """Kenmerken van alle covers van deze gebruiker; alleen nieuwe worden berekend."""
    rows = con.execute("SELECT covers.game_id, covers.version FROM covers JOIN games "
                       "ON games.id = covers.game_id WHERE games.owner_id=%s", (owner_id,)).fetchall()
    with _lock:
        missing = [r["game_id"] for r in rows
                   if _cache.get(r["game_id"], (None,))[0] != r["version"]]
        for start in range(0, len(missing), 100):
            batch = missing[start:start + 100]
            marks = ",".join(["%s"] * len(batch))
            for row in con.execute(f"SELECT game_id, version, image FROM covers "
                                   f"WHERE game_id IN ({marks})", batch).fetchall():
                _cache[row["game_id"]] = (row["version"], *_features(bytes(row["image"]), 400, 350))
        return {r["game_id"]: _cache[r["game_id"]][1:] for r in rows if r["game_id"] in _cache}


def _plausible(homography, cover_points):
    """Een echt hoesje blijft een vierhoek van redelijke vorm; toeval geeft een vouw of streep."""
    import cv2
    import numpy as np

    width, height = cover_points.max(axis=0)
    corners = np.float32([[0, 0], [width, 0], [width, height], [0, height]]).reshape(-1, 1, 2)
    seen = cv2.perspectiveTransform(corners, homography).reshape(-1, 2)
    if not cv2.isContourConvex(seen):
        return False
    sides = [float(np.linalg.norm(seen[i] - seen[(i + 1) % 4])) for i in range(4)]
    across, down = (sides[0] + sides[2]) / 2, (sides[1] + sides[3]) / 2
    if min(across, down) < 150:  # op de foto van 900 punten is een hoesje niet piepklein
        return False
    stretch = (across / down) / (width / height)
    opposite = max(sides[0], sides[2]) / min(sides[0], sides[2]), max(sides[1], sides[3]) / min(sides[1], sides[3])
    return 0.6 < stretch < 1.7 and max(opposite) < 1.6


def rank(con, owner_id, photo, limit=6):
    """(game-id, zeker) van de covers die op de foto staan, de beste eerst."""
    import cv2
    import numpy as np

    points, described = _features(photo, 900, 1500)
    if described is None:
        return []
    covers = _load(con, owner_id)
    matcher = cv2.BFMatcher(cv2.NORM_HAMMING)
    rough = []
    for game_id, (cover_points, cover_described) in covers.items():
        if cover_described is None:
            continue
        pairs = matcher.knnMatch(cover_described, described, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
        if len(good) >= MIN_MATCHES:
            rough.append((len(good), game_id, good))
    rough.sort(key=lambda r: (-r[0], r[1]))
    scored = []
    for _, game_id, good in rough[:CANDIDATES]:
        cover_points = covers[game_id][0]
        source = cover_points[[m.queryIdx for m in good]]
        target = points[[m.trainIdx for m in good]]
        homography, mask = cv2.findHomography(source, target, cv2.RANSAC, 4.0)
        if homography is None or not _plausible(homography, cover_points):
            continue
        # Eén punt in de foto telt maar één keer, anders wint een wazige vlek.
        inliers = len(np.unique(target[mask.ravel() == 1], axis=0))
        if inliers >= MIN_MATCHES:
            scored.append((inliers, game_id))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [(game_id, inliers >= SURE) for inliers, game_id in scored
            if inliers >= scored[0][0] * 0.5][:limit]
