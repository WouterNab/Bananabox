"""Foto van een hoesje herkennen aan het plaatje, en moeilijke streepjescodes."""
import io
import random

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

import app as application
import barcode
import covermatch
import db


def art(seed):
    """Een verzonnen cover met veel vormen."""
    r = random.Random(seed)
    image = Image.new("RGB", (264, 352), (r.randrange(256), r.randrange(256), r.randrange(256)))
    draw = ImageDraw.Draw(image)
    for _ in range(90):
        x, y, size = r.randrange(264), r.randrange(352), r.randrange(8, 70)
        colour = (r.randrange(256), r.randrange(256), r.randrange(256))
        shape = r.choice((draw.rectangle, draw.ellipse))
        shape((x, y, x + size, y + r.randrange(8, 70)), fill=colour, outline=(0, 0, 0))
    return image


def jpeg(image):
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def photo(cover):
    """De cover schuin, kleiner en waziger, op een tafel."""
    big = cover.resize((600, 800))
    big = big.transform(big.size, Image.Transform.QUAD,
                        (30, 10, 0, 780, 600, 800, 560, 40), Image.Resampling.BICUBIC)
    table = Image.new("RGB", (1200, 1600), (120, 90, 60))
    table.paste(big.rotate(12, expand=True, fillcolor=(120, 90, 60)), (220, 300))
    return jpeg(ImageEnhance.Brightness(table.filter(ImageFilter.GaussianBlur(1.2))).enhance(0.8))


application.create_app()
with db.connect() as con:
    user = con.execute("INSERT INTO users (username, password_hash) VALUES "
                       "(%s, '!') RETURNING id", (f"cover{random.randrange(10**9)}",)).fetchone()["id"]
    list_id = con.execute("INSERT INTO lists (owner_id, name, kind) VALUES (%s,'Covers','games') "
                          "RETURNING id", (user,)).fetchone()["id"]
    games = []
    for n in range(25):
        game_id = con.execute("INSERT INTO games (owner_id, list_id, title, platform) "
                              "VALUES (%s,%s,%s,'PS2') RETURNING id", (user, list_id, f"Spel {n}")).fetchone()["id"]
        con.execute("INSERT INTO covers VALUES (%s,%s,1)", (game_id, jpeg(art(n))))
        games.append(game_id)
    for n in (0, 7, 19):
        found = covermatch.rank(con, user, photo(art(n)))
        assert [i for i, _ in found[:1]] == [games[n]], (n, found)
    assert covermatch.rank(con, user, photo(art(999))) == [], "onbekende cover levert niets op"
    # Een vervangen cover wordt opnieuw bekeken.
    con.execute("UPDATE covers SET image=%s, version=2 WHERE game_id=%s", (jpeg(art(999)), games[3]))
    assert covermatch.rank(con, user, photo(art(999)))[0][0] == games[3]
    con.execute("DELETE FROM games WHERE owner_id=%s", (user,))
    con.execute("DELETE FROM users WHERE id=%s", (user,))


def ean13(digits):
    """Tekent een EAN-13, zoals op een doosje."""
    left = ["0001101", "0011001", "0010011", "0111101", "0100011", "0110001", "0101111",
            "0111011", "0110111", "0001011"]
    parity = ["LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG", "LGGLLG", "LGGGLL", "LGLGLG",
              "LGLGGL", "LGGLGL"]
    right = ["".join("1" if b == "0" else "0" for b in code) for code in left]
    bits = "101"
    for digit, kind in zip(digits[1:7], parity[int(digits[0])]):
        bits += left[int(digit)] if kind == "L" else right[int(digit)][::-1]
    bits += "01010" + "".join(right[int(d)] for d in digits[7:]) + "101"
    image = Image.new("L", (len(bits) * 3 + 60, 150), 255)
    draw = ImageDraw.Draw(image)
    for i, bit in enumerate(bits):
        if bit == "1":
            draw.rectangle((30 + i * 3, 15, 32 + i * 3, 135), fill=0)
    return image


code = "4006381333931"
box = Image.new("L", (1800, 2400), 170)
box.paste(ean13(code).point(lambda p: 90 + p * 0.45), (700, 1130))  # klein en flets
assert barcode.read(jpeg(box.rotate(17, fillcolor=170))) == code
print("hoesje en streepjescode: geslaagd")
