"""Verzonnen testgegevens: een Excelbestand met games en een foto van een hoesje."""
import datetime as dt

import openpyxl
from PIL import Image, ImageDraw, ImageFont

GAMES, NO_MANUAL = 200, 15  # aantallen die de schermtests controleren

NAMED = [
    ("PS4", "2Dark", "2Dark", "Adventure"),
    ("PS3", "Assassin's Creed IV: Black Flag", "Assassin's Creed", "Action"),
    ("PS4", "Assassin's Creed IV: Black Flag", "Assassin's Creed", "Action"),
    ("Switch", "The Legend of Zelda: Breath of the Wild", "Zelda", "Adventure"),
    ("Switch", "Mario Kart 8 Deluxe", "Mario Kart", "Race"),
    ("PS4", "Minecraft", "Minecraft", "Adventure"),
]


def workbook(path):
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.append(["Platform", "Title", "Series", "Genre", "Completion", "Date added",
                  "Date completed", "Game", "Case", "Instructions"])
    rows = [list(game) for game in NAMED]
    for number in range(GAMES - len(NAMED)):
        rows.append([("PS2", "PS3", "PS4", "Xbox 360", "Wii")[number % 5], f"Proefspel {number:03}",
                     f"Proefreeks {number % 20}", ("Action", "Race", "Sport")[number % 3]])
    today = dt.date.today()
    for number, row in enumerate(rows):
        done = number % 4 == 1
        sheet.append(row + ["Completed" if done else "Not started", today - dt.timedelta(days=number),
                            today if done else None, "Good", "Good",
                            "Missing" if len(rows) - number <= NO_MANUAL else "Good"])
    book.save(path)


def cover_photo(path):
    """Een hoesje met de titel groot genoeg om te lezen, scheef op een tafel."""
    box = Image.new("RGB", (620, 800), (40, 120, 60))
    draw = ImageDraw.Draw(box)
    big, small = ImageFont.load_default(size=96), ImageFont.load_default(size=48)
    draw.rectangle((0, 0, 620, 90), fill=(0, 60, 160))
    draw.text((40, 20), "PS4", font=small, fill="white")
    draw.text((50, 180), "MINECRAFT", font=big, fill="white")
    for n in range(60):  # hoekjes en randen om aan te herkennen
        x, y = 40 + (n * 97) % 520, 360 + (n * 53) % 380
        draw.rectangle((x, y, x + 20 + n % 30, y + 20 + n % 17), outline=(250, 220, 90), width=4)
    table = Image.new("RGB", (900, 1100), (150, 130, 110))
    table.paste(box.rotate(3, expand=True, fillcolor=(150, 130, 110)), (110, 130))
    table.save(path, "JPEG", quality=90)
