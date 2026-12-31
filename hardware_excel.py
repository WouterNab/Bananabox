"""Hardware als extra tabblad in het Excelbestand, en weer terug."""
import openpyxl
from openpyxl.styles import Font, PatternFill

import excel
import hardware
import i18n

SHEET = "Hardware"
COLUMNS = [  # (Excel-kop, databaseveld)
    ("Id", "id"), ("Kind", "kind"), ("Platform", "platform"), ("Name", "name"),
    ("Color", "color"), ("Quantity", "quantity"), ("Status", "status"), ("Notes", "notes"),
    ("Linked to", "parent_id"), ("Price", "price"), ("Value", "value"),
    ("Loaned to", "loaned_to"), ("Loaned on", "date_loaned"), ("Barcode", "barcode"),
]


def add_sheet(wb, items):
    ws = wb.create_sheet(SHEET)
    ws.append([label for label, _ in COLUMNS])
    for n, item in enumerate(items, start=2):
        ws.append([item[f] for _, f in COLUMNS])
        for cell in ws[n]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # nooit als formule uitvoeren
            elif hasattr(cell.value, "year"):
                cell.number_format = "dd-mm-yyyy"
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F2937")
    for i in range(1, len(COLUMNS) + 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 16
    ws.freeze_panes = "A2"


def _whole(value):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _choice(value, choices, default):
    text = str(value or "").strip().lower()
    return next((c for c in choices if c.lower() == text), default)


def read(stream):
    """Geeft (items, waarschuwingen) uit het tabblad Hardware."""
    wb = excel.load(stream)
    ws = next((w for w in wb.worksheets if w.title.strip().lower() == SHEET.lower()), None)
    if ws is None:
        raise ValueError("Dit bestand heeft geen tabblad 'Hardware'.")
    rows = ws.iter_rows(values_only=True)
    head = [str(c or "").strip().lower() for c in next(rows, ())]
    if "name" not in head:
        raise ValueError("Het tabblad 'Hardware' mist de kolom 'Name'.")
    items, warnings = [], []
    for number, row in excel.limited(rows, 2):
        raw = dict(zip(head, row, strict=False))

        def get(label, raw=raw):
            return raw.get(label.lower())

        item = {f: excel.clean_text(f, get(label)) for label, f in COLUMNS
                if f in ("platform", "name", "color", "notes", "loaned_to", "barcode")}
        if not item["name"]:
            if any(v not in (None, "") for v in row):
                warnings.append(f"Rij {number}: overgeslagen, naam ontbreekt")
            continue
        item["id"], item["parent_id"] = _whole(get("Id")), _whole(get("Linked to"))
        item["kind"] = _choice(i18n.original(get("Kind")), hardware.KINDS, "Overig")
        item["status"] = _choice(i18n.original(get("Status")), hardware.STATUSES, "Niet getest")
        item["quantity"] = excel.clean_players(get("Quantity")) or 1
        for field, label in (("price", "Price"), ("value", "Value")):
            item[field] = excel.clean_money(get(label))
        item["date_loaned"] = excel.loan_date(item["loaned_to"], get("Loaned on"))
        item["present"] = [f for label, f in COLUMNS if label.lower() in head]
        items.append(item)
    return items, warnings


def same(a):
    return tuple(str(a[f] or "").strip().lower() for f in ("kind", "platform", "name", "color"))


def store(con, items, to, exact):
    """Werkt bestaande hardware bij en voegt de rest toe aan lijst 'to'.

    Herkent op Id (met hetzelfde soort), anders op soort, platform, naam en kleur.
    Bij 'exact' verdwijnt wat in deze lijst staat maar niet in het bestand.
    """
    current = con.execute("SELECT * FROM hardware WHERE owner_id=%s ORDER BY id",
                          (to["owner_id"],)).fetchall()
    by_id, free = {row["id"]: row for row in current}, {row["id"] for row in current}
    matched = [None] * len(items)
    for i, item in enumerate(items):
        row = by_id.get(item["id"])
        # Een Id uit een andere installatie mag niet iets anders overschrijven.
        if row and row["id"] in free and (row["kind"] == item["kind"]
                                          or str(row["name"]).lower() == item["name"].lower()):
            matched[i] = row
            free.discard(row["id"])
    for i, item in enumerate(items):
        if matched[i] is None:
            # Eerst in de gekozen lijst zoeken, dan in de andere.
            options = sorted((r for r in current if r["id"] in free and same(r) == same(item)),
                             key=lambda r: r["list_id"] != to["id"])
            if options:
                matched[i] = options[0]
                free.discard(options[0]["id"])
    ids, new_ids, added = [], {}, 0
    for item, row in zip(items, matched, strict=True):
        fields = [f for f in hardware.COLUMNS if f != "parent_id" and f in item["present"]]
        if row:
            con.execute(f"UPDATE hardware SET {','.join(f + '=%s' for f in fields)} WHERE id=%s",
                        [item[f] for f in fields] + [row["id"]])
            ids.append(row["id"])
        else:
            cols = [f for f in hardware.COLUMNS if f != "parent_id"] + ["list_id", "owner_id"]
            ids.append(con.execute(
                f"INSERT INTO hardware ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
                "RETURNING id",
                [item.get(f) for f in cols[:-2]] + [to["id"], to["owner_id"]]).fetchone()["id"])
            added += 1
        if item["id"] is not None:
            new_ids[item["id"]] = ids[-1]
    deleted = 0
    if exact:
        for row in current:
            if row["id"] in free and row["list_id"] == to["id"]:
                con.execute("DELETE FROM hardware WHERE id=%s", (row["id"],))
                deleted += 1
    for item, own_id in zip(items, ids, strict=True):
        if "parent_id" not in item["present"]:
            continue
        # Koppelen kan alleen aan een console in dezelfde lijst.
        con.execute(
            "UPDATE hardware h SET parent_id=(SELECT p.id FROM hardware p WHERE p.id=%s "
            "AND p.list_id=h.list_id AND p.kind='Console' AND p.id<>h.id AND h.kind<>'Console') "
            "WHERE h.id=%s", (new_ids.get(item["parent_id"]), own_id))
    return added, len(items) - added, deleted
