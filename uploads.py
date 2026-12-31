"""Controle van foto's die een gebruiker bewaart bij een game, hardware of wens."""
import io

from flask import abort, request

MAX_BYTES = 1_500_000
MAX_SIDE = 2000  # de app verkleint zelf al ruim hieronder


def photo():
    """De geüploade JPEG, opnieuw opgeslagen.

    Eerst de maten uit de kop controleren, dan pas uitpakken: een klein bestand kan anders
    enorm veel geheugen kosten. Opnieuw opslaan haalt ook locatie en andere extra gegevens weg.
    """
    from PIL import Image, ImageOps

    data = request.get_data()
    if len(data) > MAX_BYTES or not data.startswith(b"\xff\xd8\xff"):
        abort(400, "Alleen een JPEG tot 1,5 MB.")
    try:
        image = Image.open(io.BytesIO(data), formats=("JPEG",))
        if max(image.size) > MAX_SIDE:
            abort(400, "De foto is te groot: hoogstens 2000 pixels breed of hoog.")
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        abort(400, "Dit is geen bruikbare foto.")
    out = io.BytesIO()
    image.save(out, "JPEG", quality=88)
    if out.tell() > MAX_BYTES:
        abort(400, "Alleen een JPEG tot 1,5 MB.")
    return out.getvalue()
