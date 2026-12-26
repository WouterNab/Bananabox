"""Import en export in dezelfde indeling als het oorspronkelijke Excelbestand."""
import datetime as dt
import io
import zipfile

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

COLUMNS = [  # (Excel-kop, databaseveld)
    ("Platform", "platform"), ("Title", "title"), ("Edition", "edition"),
    ("Series", "series"), ("Genre", "genre"), ("Completion", "completion"),
    ("Date added", "date_added"), ("Date completed", "date_completed"),
    ("Players", "players"), ("Remarks", "remarks"), ("Game", "cond_game"),
    ("Case", "cond_case"), ("Instructions", "cond_manual"),
    ("Language", "language"), ("Region", "region"), ("Location", "location"),
    ("Price", "price"), ("Value", "value"), ("Loaned to", "loaned_to"), ("Loaned on", "date_loaned"),
    ("Barcode", "barcode"),
    ("Rating", "rating"), ("Playing", "playing"),
]
MONEY_FIELDS = ["price", "value"]
# Grenzen voor geüploade bestanden: een klein .xlsx kan uitgepakt enorm zijn.
MAX_UNPACKED = 80 * 1024 * 1024
MAX_ROWS = 50_000
FEATURES = ["Move", "Kinect", "VR", "Camera", "3D", "PRO", "Handheld",
            "Instrument", "Plus", "Gun"]
TEXT_FIELDS = ["platform", "title", "edition", "series", "genre", "completion",
               "remarks", "cond_game", "cond_case", "cond_manual", "language",
               "region", "location", "loaned_to", "barcode"]
# Alleen duidelijke schrijfvarianten worden gelijkgetrokken.
ALIASES = {
    "genre": {"vn": "Visual novel", "visual novel": "Visual novel", "rhytm": "Rhythm"},
    **{f: {"very good": "Very good"} for f in ("cond_game", "cond_case", "cond_manual")},
}


def clean_barcode(value):
    """Alleen cijfers; een UPC van 12 cijfers wordt de gelijke EAN van 13."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    digits = "".join(c for c in str(value) if c in "0123456789")
    if not 6 <= len(digits) <= 20:
        return None
    return "0" + digits if len(digits) == 12 else digits


def clean_text(field, value):
    if value is None:
        return None
    if field == "barcode":
        return clean_barcode(value)
    text = str(value).strip()[:2000]
    if not text:
        return None
    return ALIASES.get(field, {}).get(text.lower(), text)


def clean_date(value):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def clean_players(value):
    try:
        n = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 0 < n < 1000 else None


def clean_rating(value):
    """Eigen beoordeling: 1 tot en met 5 sterren."""
    try:
        n = int(float(value))
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 1 <= n <= 5 else None


def clean_flag(value):
    return str(value).strip().lower() in ("yes", "ja", "true", "1")


def loan_date(loaned_to, value):
    """Uitgeleend zonder datum: vandaag. Niet uitgeleend: geen datum."""
    return (clean_date(value) or dt.date.today()) if loaned_to else None


def clean_money(value):
    """Bedrag in euro's; accepteert ook "€ 1.250,50"."""
    if isinstance(value, str):
        value = value.replace("€", "").replace(" ", "")
        if "," in value:
            value = value.replace(".", "").replace(",", ".")
    try:
        amount = round(float(value), 2)
    except (TypeError, ValueError, OverflowError):
        return None
    return amount if 0 <= amount < 10_000_000 else None


def load(stream):
    """Opent een geüpload bestand, maar niet als het uitgepakt veel te groot is."""
    with zipfile.ZipFile(stream) as archive:
        if sum(part.file_size for part in archive.infolist()) > MAX_UNPACKED:
            raise ValueError("Dit bestand is te groot.")
    stream.seek(0)
    return openpyxl.load_workbook(stream, read_only=True, data_only=True)


def limited(rows, start):
    """Nummert de regels en stopt bij onwaarschijnlijk veel."""
    for number, row in enumerate(rows, start=start):
        if number > MAX_ROWS:
            raise ValueError(f"Dit bestand heeft meer dan {MAX_ROWS} regels.")
        yield number, row


def read_workbook(stream, present=None):
    """Geeft (games, waarschuwingen) en zoekt zelf de kopregel op.

    Vult 'present' met de velden die een kolom hebben.
    """
    wb = load(stream)
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        for number, row in enumerate(rows, start=1):
            head = [str(c or "").strip().lower() for c in row]
            if "title" in head and "platform" in head:
                if present is not None:
                    present.update(f for label, f in COLUMNS if label.lower() in head)
                    present.update(f for f in FEATURES if f.lower() in head)
                return _read_rows(rows, head, number)
            if number >= 10:
                break
    raise ValueError("Geen kopregel met 'Platform' en 'Title' gevonden.")


def _read_rows(rows, head, header_row):
    index = {name: i for i, name in enumerate(head) if name}
    games, warnings = [], []
    for number, row in limited(rows, header_row + 1):
        def get(name, row=row):
            i = index.get(name.lower())
            return row[i] if i is not None and i < len(row) else None

        game = {}
        for label, field in COLUMNS:
            raw = get(label)
            if field.startswith("date_"):
                game[field] = clean_date(raw)
                if raw not in (None, "") and game[field] is None:
                    warnings.append(f"Rij {number}: datum '{raw}' niet herkend")
            elif field in MONEY_FIELDS:
                game[field] = clean_money(raw)
                if raw not in (None, "") and game[field] is None:
                    warnings.append(f"Rij {number}: bedrag '{raw}' niet herkend")
            elif field == "players":
                game[field] = clean_players(raw)
            elif field == "rating":
                game[field] = clean_rating(raw)
            elif field == "playing":
                game[field] = clean_flag(raw)
            else:
                game[field] = clean_text(field, raw)
        if not game["title"] or not game["platform"]:
            if game["title"] or game["platform"]:
                warnings.append(f"Rij {number}: overgeslagen, titel of platform ontbreekt")
            continue
        game["features"] = [f for f in FEATURES
                            if str(get(f) or "").strip().lower() in ("yes", "ja")]
        games.append(game)
    return games, warnings


def write_workbook(games, extra=None):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DB Software"
    headers = ["Id"] + [c[0] for c in COLUMNS] + FEATURES
    ws.append(headers)
    for n, game in enumerate(games, start=1):
        ws.append([n] + [("Yes" if game[f] else "No") if f == "playing" else game[f] for _, f in COLUMNS]
                  + ["Yes" if f in game["features"] else "No" for f in FEATURES])
        for cell in ws[n + 1]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # nooit als formule uitvoeren
            elif isinstance(cell.value, dt.date):
                cell.number_format = "dd-mm-yyyy"
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F2937")
        cell.alignment = Alignment(vertical="center")
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 14
    ws.column_dimensions["C"].width = 48
    ws.freeze_panes = "D2"
    if games:
        table = Table(displayName="Games",
                      ref=f"A1:{openpyxl.utils.get_column_letter(len(headers))}{len(games) + 1}")
        table.tableStyleInfo = TableStyleInfo(name="TableStyleLight1", showRowStripes=True)
        ws.add_table(table)
    if extra:
        extra(wb)
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return out
