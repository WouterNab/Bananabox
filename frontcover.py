"""Herkent een game aan een foto van de voorkant: tekst lezen en vergelijken met de titels."""
import difflib
import io
import os
import re
import subprocess

from flask import abort

MAX_PIXELS = 20_000_000
# Staat op bijna elk doosje en zegt dus niets over welke game het is.
COMMON = {"the", "and", "of", "edition", "game", "playstation", "nintendo", "xbox", "switch", "sega"}


def words_in(text):
    cleaned = re.sub(r"[^a-z0-9\s]", "", text.lower())
    return {w for w in cleaned.split() if (len(w) >= 3 or w.isdigit()) and w not in COMMON}


def read_words(data):
    from PIL import Image, ImageOps

    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.width * image.height > MAX_PIXELS:
            abort(400, "De foto is te groot.")
        image = ImageOps.exif_transpose(image).convert("L")
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(400, "Dit is geen bruikbare foto.")
    words = set()
    for variant in _smoothed(image):
        words |= _ocr(variant)
    # Titels hebben alle formaten en kleuren; een paar varianten lezen samen veel meer.
    for size in (1000, 1600, 2400):
        small = image.copy()
        small.thumbnail((size, size))
        for variant in (small, small.point(lambda p: 255 if p > 170 else 0)):
            words |= _ocr(variant)
    return words


def _smoothed(image):
    """Blokkerige of gebarsten logo's (zoals Minecraft) leest OCR pas als ze gladgestreken zijn."""
    from PIL import ImageFilter

    wide = image.resize((1000, max(1, round(image.height * 1000 / image.width))))
    yield wide.filter(ImageFilter.MedianFilter(5))
    half = wide.resize((500, max(1, wide.height // 2)))
    closed = half.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    yield closed.point(lambda p: 0 if p > 150 else 255)


def _ocr(image):
    png = io.BytesIO()
    image.save(png, "PNG")
    try:
        out = subprocess.run(
            ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "11"],
            input=png.getvalue(), capture_output=True, timeout=20, check=True,
            env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout
    except (OSError, subprocess.SubprocessError):
        abort(400, "De tekst op de foto kon niet worden gelezen.")
    return words_in(out.decode("utf-8", "replace"))


def platform_on(words):
    """Het platform dat bovenaan het doosje staat, als dat leesbaar was."""
    for word in words:
        found = re.fullmatch(r"(?:ps|playstat[a-z]*?)([2345])[a-z]?", word)
        if found:
            return "ps" + found[1]
    return None


def rank(words, games, limit=6):
    """De games waarvan de titel het best in de gelezen woorden terugkomt."""
    seen = {}

    def likeness(word):
        if word not in seen:
            if word.isdigit():  # FIFA 19 is niet FIFA 18
                seen[word] = 1.0 if word in words else 0.0
            else:
                best = max((difflib.SequenceMatcher(None, word, w).ratio() for w in words
                            if abs(len(w) - len(word)) <= 4), default=0.0)
                seen[word] = best if best >= 0.75 else 0.0
        return seen[word]

    scored = []
    for game in games:
        title = words_in(game["title"].replace("-", " ").replace(":", " "))
        total = sum(map(len, title))
        hit = sum(len(w) * likeness(w) for w in title)
        if hit >= 3 and hit / total >= 0.5:
            scored.append((hit * (hit / total) ** 2, game))
    platform = platform_on(words)
    scored.sort(key=lambda s: (-s[0], s[1]["platform"].lower() != platform,
                               s[1]["title"].lower(), s[1]["platform"]))
    # Alleen wat in de buurt komt van de beste; de rest is toeval.
    return [game for score, game in scored if score >= scored[0][0] * 0.4][:limit]
