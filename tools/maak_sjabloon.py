"""Maakt static/Bananabox_sjabloon.xlsx en de Engelse Bananabox_template.xlsx. Draai na een kolomwijziging: python tools/maak_sjabloon.py"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import openpyxl  # noqa: E402
from openpyxl.styles import Alignment, Font  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

import excel  # noqa: E402
import hardware  # noqa: E402
import hardware_excel  # noqa: E402

YES_NO = ["Yes", "No"]
GAMES = {
    "Platform": "Verplicht. Bijvoorbeeld PlayStation 2 of Switch.",
    "Title": "Verplicht. De naam van de game.",
    "Edition": "Uitgave, bijvoorbeeld Limited Edition.",
    "Series": "Reeks waar de game bij hoort.",
    "Genre": "Vrij in te vullen.",
    "Completion": "Not started, Started, Main story enzovoort. Eigen tekst mag ook.",
    "Date added": "Datum, als dd-mm-jjjj.",
    "Date completed": "Datum, als dd-mm-jjjj.",
    "Players": "Aantal spelers, een getal.",
    "Remarks": "Opmerking.",
    "Game": "Staat van de game, bijvoorbeeld Very good.",
    "Case": "Staat van het doosje.",
    "Instructions": "Staat van het boekje.",
    "Language": "Taal.",
    "Region": "Regio, bijvoorbeeld PAL.",
    "Location": "Waar de game ligt.",
    "Price": "Aankoopprijs in euro's.",
    "Value": "Waarde nu in euro's.",
    "Loaned to": "Aan wie de game is uitgeleend.",
    "Loaned on": "Datum van uitlenen.",
    "Barcode": "Streepjescode, alleen cijfers.",
    "Rating": "Je eigen sterren: 1 tot en met 5.",
    "Playing": "Yes als je de game nu speelt.",
}
HARDWARE = {
    "Id": "Leeg laten bij nieuwe regels. In een export staat hier het nummer.",
    "Kind": ", ".join(hardware.KINDS) + ".",
    "Platform": "Bijvoorbeeld PlayStation 2.",
    "Name": "Verplicht. Bijvoorbeeld DualShock 2.",
    "Color": "Kleur.",
    "Quantity": "Aantal; leeg telt als 1.",
    "Status": ", ".join(hardware.STATUSES) + ".",
    "Notes": "Opmerking.",
    "Linked to": "Id van de console in dit tabblad waar het bij hoort.",
    "Price": "Aankoopprijs in euro's.",
    "Value": "Waarde nu in euro's.",
    "Loaned to": "Aan wie het is uitgeleend.",
    "Loaned on": "Datum van uitlenen.",
}


GAMES_EN = {
    "Platform": "Required. For example PlayStation 2 or Switch.",
    "Title": "Required. The name of the game.",
    "Edition": "Edition, for example Limited Edition.",
    "Series": "Series the game belongs to.",
    "Genre": "Free text.",
    "Completion": "Not started, Started, Main story and so on. Your own text is fine too.",
    "Date added": "Date, as dd-mm-yyyy.",
    "Date completed": "Date, as dd-mm-yyyy.",
    "Players": "Number of players.",
    "Remarks": "Remarks.",
    "Game": "Condition of the game, for example Very good.",
    "Case": "Condition of the case.",
    "Instructions": "Condition of the manual.",
    "Language": "Language.",
    "Region": "Region, for example PAL.",
    "Location": "Where the game is.",
    "Price": "Purchase price in euros.",
    "Value": "Value now in euros.",
    "Loaned to": "Who the game is on loan to.",
    "Loaned on": "Date it was lent out.",
    "Barcode": "Barcode, digits only.",
    "Rating": "Your own stars: 1 to 5.",
    "Playing": "Yes if you are playing the game now.",
}
HARDWARE_EN = {
    "Id": "Leave empty for new rows. An export has the number here.",
    "Kind": ", ".join(hardware.KINDS) + " (Dutch or English).",
    "Platform": "For example PlayStation 2.",
    "Name": "Required. For example DualShock 2.",
    "Color": "Colour.",
    "Quantity": "Quantity; empty counts as 1.",
    "Status": ", ".join(hardware.STATUSES) + " (Dutch or English).",
    "Notes": "Remarks.",
    "Linked to": "Id of the console on this tab that it belongs to.",
    "Price": "Purchase price in euros.",
    "Value": "Value now in euros.",
    "Loaned to": "Who it is on loan to.",
    "Loaned on": "Date it was lent out.",
}
TEXTS = {
    "nl": ("Uitleg", "Bananabox-sjabloon",
           "Vul je games in op het tabblad 'DB Software' en je hardware op 'Hardware'. "
           "Laat de kopregels staan. Importeren doe je via Instellingen, Excel.",
           "Tabblad DB Software", "Yes als de game dit heeft of nodig heeft.", "Mag leeg blijven.",
           "Tabblad Hardware", GAMES, HARDWARE, "Bananabox_sjabloon.xlsx"),
    "en": ("Help", "Bananabox template",
           "Enter your games on the 'DB Software' tab and your hardware on 'Hardware'. "
           "Keep the header rows. Import via Settings, Excel.",
           "Tab DB Software", "Yes if the game has or needs this.", "May stay empty.",
           "Tab Hardware", GAMES_EN, HARDWARE_EN, "Bananabox_template.xlsx"),
}


def build(lang="nl"):
    sheet, title, intro, games_head, feature, empty, hw_head, game_text, hw_text, _ = TEXTS[lang]
    out = excel.write_workbook([], lambda wb: hardware_excel.add_sheet(wb, []))
    wb = openpyxl.load_workbook(out)
    games, hw = wb.worksheets

    def choices(ws, column, values):
        head = [c.value for c in ws[1]]
        letter = openpyxl.utils.get_column_letter(head.index(column) + 1)
        rule = DataValidation(type="list", formula1='"' + ",".join(values) + '"', allow_blank=True)
        rule.add(f"{letter}2:{letter}5000")
        ws.add_data_validation(rule)

    for name in excel.FEATURES + ["Playing"]:
        choices(games, name, YES_NO)
    choices(hw, "Kind", hardware.KINDS)
    choices(hw, "Status", hardware.STATUSES)

    info = wb.create_sheet(sheet)
    info.column_dimensions["A"].width = 26
    info.column_dimensions["B"].width = 80

    def line(a, b="", bold=False):
        info.append([a, b])
        for cell in info[info.max_row]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.font = Font(bold=bold)

    line(title, bold=True)
    line(intro)
    line("")
    line(games_head, bold=True)
    for label, _ in excel.COLUMNS:
        line(label, game_text[label])
    line(", ".join(excel.FEATURES), feature)
    line("Id", empty)
    line("")
    line(hw_head, bold=True)
    for label, _ in hardware_excel.COLUMNS:
        line(label, hw_text[label])
    info.merge_cells("A2:B2")
    info.row_dimensions[2].height = 34
    result = io.BytesIO()
    wb.save(result)
    return result.getvalue()


if __name__ == "__main__":
    for lang, texts in TEXTS.items():
        (ROOT / "static" / texts[-1]).write_bytes(build(lang))
