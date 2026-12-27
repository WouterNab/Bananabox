"""Het Excelsjabloon moet dezelfde kolommen hebben als de import verwacht."""
import io

import openpyxl

import excel
import hardware_excel

wb = openpyxl.load_workbook("static/Bananabox_sjabloon.xlsx")
assert wb.sheetnames == ["DB Software", "Hardware", "Uitleg"]
games, hw = wb["DB Software"], wb["Hardware"]
assert [c.value for c in games[1]] == ["Id"] + [c[0] for c in excel.COLUMNS] + excel.FEATURES
assert [c.value for c in hw[1]] == [c[0] for c in hardware_excel.COLUMNS]
assert games.max_row == 1 and hw.max_row == 1, "sjabloon moet leeg zijn"

# Een ingevulde regel moet gewoon te importeren zijn.
head = [c.value for c in games[1]]
games.cell(2, head.index("Platform") + 1, "Switch")
games.cell(2, head.index("Title") + 1, "Voorbeeld")
filled = io.BytesIO()
wb.save(filled)
filled.seek(0)
found, warnings = excel.read_workbook(filled)
assert [g["title"] for g in found] == ["Voorbeeld"] and not warnings, (found, warnings)
english = openpyxl.load_workbook("static/Bananabox_template.xlsx")
assert english.sheetnames == ["DB Software", "Hardware", "Help"]
for name in ("DB Software", "Hardware"):
    assert [c.value for c in english[name][1]] == [c.value for c in openpyxl.load_workbook(
        "static/Bananabox_sjabloon.xlsx")[name][1]]
print("sjabloon: geslaagd")
