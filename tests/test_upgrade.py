"""Test dat bestaande gegevens goed meegaan naar lijsten (stap 4). Alles wordt teruggedraaid."""
import db

with db.connect() as con:
    con.execute("CREATE SCHEMA upgradetest")
    con.execute("SET LOCAL search_path TO upgradetest")
    for statements in db.MIGRATIONS[:3]:
        for statement in statements:
            con.execute(statement)

    def new(table, **values):
        return con.execute(
            f"INSERT INTO {table} ({','.join(values)}) VALUES ({','.join(['%s'] * len(values))}) "
            "RETURNING id", list(values.values())).fetchone()["id"]

    me = new("users", username="a", password_hash="x")
    new("users", username="nieuw", password_hash="x")
    game = new("games", owner_id=me, platform="PS2", title="Uit collectie")
    new("hardware", owner_id=me, kind="Console", name="PS2", status="Werkt")
    wish = new("lists", owner_id=me, name="Wishlist", kind="wishlist")
    fav = new("lists", owner_id=me, name="Favorieten", kind="custom")
    new("list_items", list_id=fav, game_id=game, kind="Game")
    new("list_items", list_id=fav, kind="Game", title="Los", notes="n")
    new("list_items", list_id=fav, kind="Controller", title="Pad")
    new("list_items", list_id=wish, kind="Game", title="Wens")

    for statement in db.MIGRATIONS[3]:
        con.execute(statement)

    def rows(sql):
        return [tuple(r.values()) for r in con.execute(sql).fetchall()]

    assert rows("SELECT g.title, l.name, g.platform FROM games g JOIN lists l ON l.id=g.list_id "
                "ORDER BY g.id") == [("Uit collectie", "Mijn collectie", "PS2"),
                                     ("Los", "Favorieten", "Onbekend")]
    assert rows("SELECT h.name AS item, l.name AS list FROM hardware h JOIN lists l ON l.id=h.list_id "
                "ORDER BY h.id") == [("PS2", "Mijn hardware"), ("Pad", "Mijn hardware")]
    assert rows("SELECT game_id, title FROM list_items ORDER BY id") == [(game, None), (None, "Wens")]
    assert rows("SELECT count(*) AS n FROM lists WHERE is_default") == [(4,)]
    assert rows(f"SELECT kind FROM lists WHERE id={fav}") == [("games",)]
    con.rollback()
print("Upgradetest geslaagd")
