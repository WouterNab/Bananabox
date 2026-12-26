"""Maakt static/Bananabox_sjabloon.xlsx. Draai na een kolomwijziging: python tools/maak_sjabloon.py"""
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


def build():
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

    info = wb.create_sheet("Uitleg")
    info.column_dimensions["A"].width = 26
    info.column_dimensions["B"].width = 80

    def line(a, b="", bold=False):
        info.append([a, b])
        for cell in info[info.max_row]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            cell.font = Font(bold=bold)

    line("Bananabox-sjabloon", bold=True)
    line("Vul je games in op het tabblad 'DB Software' en je hardware op 'Hardware'. "
         "Laat de kopregels staan. Importeren doe je via Instellingen, Excel.")
    line("")
    line("Tabblad DB Software", bold=True)
    for label, _ in excel.COLUMNS:
        line(label, GAMES[label])
    line(", ".join(excel.FEATURES), "Yes als de game dit heeft of nodig heeft.")
    line("Id", "Mag leeg blijven.")
    line("")
    line("Tabblad Hardware", bold=True)
    for label, _ in hardware_excel.COLUMNS:
        line(label, HARDWARE[label])
    info.merge_cells("A2:B2")
    info.row_dimensions[2].height = 34
    result = io.BytesIO()
    wb.save(result)
    return result.getvalue()


if __name__ == "__main__":
    (ROOT / "static" / "Bananabox_sjabloon.xlsx").write_bytes(build())
