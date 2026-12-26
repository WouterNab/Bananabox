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
    for found in zxingcpp.read_barcodes(image):
        if found.text.isdigit() and len(found.text) in (8, 12, 13):
            return found.text
    return None
