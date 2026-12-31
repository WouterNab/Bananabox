"""Leest een streepjescode (EAN/UPC) uit een foto."""
import io

from flask import abort

MAX_PIXELS = 20_000_000


def read(data):
    import zxingcpp
    from PIL import Image, ImageOps

    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if image.width * image.height > MAX_PIXELS:
            abort(400, "De foto is te groot.")
        image = ImageOps.exif_transpose(image).convert("L")
    except (OSError, ValueError, Image.DecompressionBombError):
        abort(400, "Dit is geen bruikbare foto.")
    # Eerst de foto zoals hij is; lukt dat niet, dan een paar bewerkte versies.
    for variant in _variants(image):
        for found in zxingcpp.read_barcodes(variant):
            if found.text.isdigit() and len(found.text) in (8, 12, 13):
                return found.text
    return None


def _variants(image):
    from PIL import ImageFilter, ImageOps

    yield image
    contrast = ImageOps.autocontrast(image, cutoff=2)
    yield contrast
    yield contrast.filter(ImageFilter.UnsharpMask(radius=2, percent=200))
    width, height = image.size
    # Uitsnede van het midden, vergroot: voor een kleine code op een foto van het hele doosje.
    for part in (0.6, 0.35):
        box = (int(width * (1 - part) / 2), int(height * (1 - part) / 2),
               int(width * (1 + part) / 2), int(height * (1 + part) / 2))
        crop = contrast.crop(box)
        yield crop.resize((crop.width * 2, crop.height * 2))
    for angle in (20, -20, 45):
        yield contrast.rotate(angle, expand=True, fillcolor=255)
