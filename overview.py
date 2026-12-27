"""Verzekeringsoverzicht: een pagina om af te drukken of als PDF te bewaren."""
import datetime as dt

from flask import g, render_template, request

import db
import i18n
from web import login_required


def euro(amount):
    if amount is None:
        return ""
    if i18n.language() == "en":
        return f"€ {amount:,.2f}"
    return "€ " + f"{amount:,.2f}".translate(str.maketrans(",.", ".,"))


def register(app):
    app.jinja_env.filters["euro"] = euro

    @app.get("/overzicht")
    @login_required
    def overview():
        with db.connect() as con:  # alleen je eigen spullen
            games = con.execute(
                "SELECT title, platform, edition, price, value FROM games WHERE owner_id=%s "
                "ORDER BY lower(platform), lower(title), id", (g.user["id"],)).fetchall()
            items = con.execute(
                "SELECT name, platform, color, status, quantity, price, value FROM hardware "
                "WHERE owner_id=%s ORDER BY lower(platform), lower(name), id", (g.user["id"],)).fetchall()
        platforms = {}
        total = dict.fromkeys(("games", "hardware", "price", "value",
                               "games_without", "hardware_without"), 0)
        for kind, rows in (("games", games), ("hardware", items)):
            for row in rows:
                for field in ("price", "value"):
                    row[field] = None if row[field] is None else float(row[field])
                amount = (row.get("quantity") or 1)
                name = row["platform"] or i18n.t("Overig")
                p = platforms.setdefault(name.lower(), {"name": name, "games": 0, "hardware": 0,
                                                        "price": 0, "value": 0})
                for target in (p, total):
                    target[kind] += amount
                    target["price"] += (row["price"] or 0) * amount
                    target["value"] += (row["value"] or 0) * amount
                if row["value"] is None:
                    total[kind + "_without"] += amount
        return render_template("overview.html", user=g.user, games=games, hardware=items,
                               platforms=[platforms[k] for k in sorted(platforms)], total=total,
                               today=dt.date.today().strftime("%d/%m/%Y" if i18n.language() == "en" else "%d-%m-%Y"),
                               short=request.args.get("kort") == "1")
