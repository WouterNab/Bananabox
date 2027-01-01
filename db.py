import logging
import os
import time

import psycopg
from psycopg.rows import dict_row

log = logging.getLogger("gunicorn.error")

# Elke stap is een lijst SQL-opdrachten. Wijzig een uitgebrachte stap nooit meer;
# voeg voor een databasewijziging een nieuwe stap onderaan toe.
MIGRATIONS = [
    [  # 1: eerste versie
        """CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin BOOLEAN NOT NULL DEFAULT FALSE,
            session_version INTEGER NOT NULL DEFAULT 1)""",
        "CREATE UNIQUE INDEX IF NOT EXISTS users_name ON users (lower(username))",
        "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)",
        """CREATE TABLE IF NOT EXISTS games (
            id SERIAL PRIMARY KEY,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            platform TEXT NOT NULL, title TEXT NOT NULL,
            edition TEXT, series TEXT, genre TEXT,
            completion TEXT, date_added DATE, date_completed DATE,
            players INTEGER, remarks TEXT,
            cond_game TEXT, cond_case TEXT, cond_manual TEXT,
            language TEXT, region TEXT, location TEXT,
            features TEXT NOT NULL DEFAULT '')""",
        "CREATE INDEX IF NOT EXISTS games_owner ON games (owner_id)",
        """CREATE TABLE IF NOT EXISTS covers (
            game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
            image BYTEA NOT NULL,
            version BIGINT NOT NULL)""",
    ],
    [  # 2: hardware
        """CREATE TABLE hardware (
            id SERIAL PRIMARY KEY,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            kind TEXT NOT NULL, platform TEXT, name TEXT NOT NULL, color TEXT,
            quantity INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL, notes TEXT,
            parent_id INTEGER REFERENCES hardware(id) ON DELETE SET NULL)""",
        "CREATE INDEX hardware_owner ON hardware (owner_id)",
        """CREATE TABLE hardware_images (
            hardware_id INTEGER PRIMARY KEY REFERENCES hardware(id) ON DELETE CASCADE,
            image BYTEA NOT NULL, version BIGINT NOT NULL, credit TEXT)""",
    ],
    [  # 3: wishlist en eigen lijsten
        """CREATE TABLE lists (
            id SERIAL PRIMARY KEY,
            owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL, kind TEXT NOT NULL)""",
        "CREATE UNIQUE INDEX lists_wishlist ON lists (owner_id) WHERE kind = 'wishlist'",
        """CREATE TABLE list_items (
            id SERIAL PRIMARY KEY,
            list_id INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
            game_id INTEGER REFERENCES games(id) ON DELETE CASCADE,
            kind TEXT NOT NULL, title TEXT, platform TEXT, notes TEXT,
            added_by INTEGER REFERENCES users(id) ON DELETE SET NULL)""",
        "CREATE UNIQUE INDEX list_items_game ON list_items (list_id, game_id)",
        """CREATE TABLE list_shares (
            list_id INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            can_edit BOOLEAN NOT NULL,
            PRIMARY KEY (list_id, user_id))""",
    ],
    [  # 4: elke collectie en elke hardwareverzameling is een lijst
        "ALTER TABLE lists ADD COLUMN is_default BOOLEAN NOT NULL DEFAULT FALSE",
        "UPDATE lists SET kind='games' WHERE kind='custom'",
        "INSERT INTO lists (owner_id, name, kind, is_default) "
        "SELECT id, 'Mijn collectie', 'games', TRUE FROM users",
        "INSERT INTO lists (owner_id, name, kind, is_default) "
        "SELECT id, 'Mijn hardware', 'hardware', TRUE FROM users",
        "CREATE UNIQUE INDEX lists_default ON lists (owner_id, kind) WHERE is_default",
        "ALTER TABLE games ADD COLUMN list_id INTEGER REFERENCES lists(id) ON DELETE CASCADE",
        "ALTER TABLE hardware ADD COLUMN list_id INTEGER REFERENCES lists(id) ON DELETE CASCADE",
        "UPDATE games SET list_id=(SELECT l.id FROM lists l WHERE l.owner_id=games.owner_id "
        "AND l.kind='games' AND l.is_default)",
        "UPDATE hardware SET list_id=(SELECT l.id FROM lists l WHERE l.owner_id=hardware.owner_id "
        "AND l.kind='hardware' AND l.is_default)",
        # Losse items op een eigen lijst worden echte games of hardware.
        "INSERT INTO games (owner_id, list_id, platform, title, completion, date_added, remarks) "
        "SELECT l.owner_id, l.id, COALESCE(NULLIF(i.platform, ''), 'Onbekend'), i.title, "
        "'Not started', CURRENT_DATE, i.notes FROM list_items i JOIN lists l ON l.id=i.list_id "
        "WHERE l.kind='games' AND i.game_id IS NULL AND i.kind='Game'",
        "INSERT INTO hardware (owner_id, list_id, kind, platform, name, status, notes) "
        "SELECT l.owner_id, d.id, i.kind, i.platform, i.title, 'Niet getest', i.notes "
        "FROM list_items i JOIN lists l ON l.id=i.list_id "
        "JOIN lists d ON d.owner_id=l.owner_id AND d.kind='hardware' AND d.is_default "
        "WHERE l.kind='games' AND i.game_id IS NULL AND i.kind<>'Game'",
        "DELETE FROM list_items WHERE game_id IS NULL "
        "AND list_id IN (SELECT id FROM lists WHERE kind='games')",
        "ALTER TABLE games ALTER COLUMN list_id SET NOT NULL",
        "ALTER TABLE hardware ALTER COLUMN list_id SET NOT NULL",
        "CREATE INDEX games_list ON games (list_id)",
        "CREATE INDEX hardware_list ON hardware (list_id)",
    ],
    [  # 5: aankoopprijs, waarde en uitlenen
        "ALTER TABLE games ADD COLUMN price NUMERIC(10,2), ADD COLUMN value NUMERIC(10,2), "
        "ADD COLUMN loaned_to TEXT, ADD COLUMN date_loaned DATE",
        "ALTER TABLE hardware ADD COLUMN price NUMERIC(10,2), ADD COLUMN value NUMERIC(10,2), "
        "ADD COLUMN loaned_to TEXT, ADD COLUMN date_loaned DATE",
    ],
    [  # 6: extra informatie per game (opgehaald bij IGDB en RAWG)
        """CREATE TABLE game_info (
            game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE,
            data TEXT NOT NULL, fetched BIGINT NOT NULL)""",
    ],
    [  # 7: streepjescode per game
        "ALTER TABLE games ADD COLUMN barcode TEXT",
    ],
    [  # 8: eigen beoordeling en "nu aan het spelen"
        "ALTER TABLE games ADD COLUMN rating SMALLINT, "
        "ADD COLUMN playing BOOLEAN NOT NULL DEFAULT FALSE",
    ],
    [  # 9: inloggen met Google, streepjescode op de wishlist
        "ALTER TABLE users ADD COLUMN email TEXT, ADD COLUMN google_sub TEXT",
        "CREATE UNIQUE INDEX users_email ON users (lower(email))",
        "CREATE UNIQUE INDEX users_google ON users (google_sub)",
        "ALTER TABLE list_items ADD COLUMN barcode TEXT",
    ],
    [  # 10: wishlist met prioriteit en maximumprijs
        "ALTER TABLE list_items ADD COLUMN priority SMALLINT, ADD COLUMN max_price NUMERIC(10,2)",
    ],
    [  # 11: zelf een account aanmaken, eventueel na goedkeuring
        "ALTER TABLE users ADD COLUMN approved BOOLEAN NOT NULL DEFAULT TRUE",
    ],
    [  # 12: offline gemaakte wijzigingen niet twee keer uitvoeren
        "CREATE TABLE sync_done (user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
        "key TEXT NOT NULL, done TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (user_id, key))",
    ],
    [  # 13: inloggen met een passkey
        "CREATE TABLE passkeys (id TEXT PRIMARY KEY, "
        "user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, "
        "public_key BYTEA NOT NULL, algorithm INTEGER NOT NULL, sign_count BIGINT NOT NULL, "
        "name TEXT NOT NULL, created TIMESTAMPTZ NOT NULL DEFAULT now(), last_used TIMESTAMPTZ)",
    ],
    [  # 14: taal per gebruiker; '' volgt de browser, wie er al was houdt Nederlands
        "ALTER TABLE users ADD COLUMN lang TEXT NOT NULL DEFAULT 'nl'",
        "ALTER TABLE users ALTER COLUMN lang SET DEFAULT ''",
    ],
    [  # 15: streepjescode bij hardware
        "ALTER TABLE hardware ADD COLUMN barcode TEXT",
    ],
    [  # 16: cover en game-informatie bij een wens
        "CREATE TABLE item_images (item_id INTEGER PRIMARY KEY REFERENCES list_items(id) "
        "ON DELETE CASCADE, image BYTEA NOT NULL, version BIGINT NOT NULL, credit TEXT)",
        "CREATE TABLE item_info (item_id INTEGER PRIMARY KEY REFERENCES list_items(id) "
        "ON DELETE CASCADE, data TEXT NOT NULL, fetched BIGINT NOT NULL)",
    ],
    [  # 17: wishlist delen met een link
        "CREATE TABLE share_links (list_id INTEGER PRIMARY KEY REFERENCES lists(id) ON DELETE CASCADE, "
        "token TEXT NOT NULL UNIQUE, created BIGINT NOT NULL)",
    ],
    [  # 18: opgehaalde vraagprijs per game
        "CREATE TABLE game_prices (game_id INTEGER PRIMARY KEY REFERENCES games(id) ON DELETE CASCADE, "
        "price NUMERIC(10,2), listings INTEGER NOT NULL DEFAULT 0, checked BIGINT NOT NULL)",
    ],
]


def connect():
    """Verbinding als context manager: commit bij succes, rollback bij een fout."""
    return psycopg.connect(
        host=os.environ.get("DB_HOST") or "db",
        port=os.environ.get("DB_PORT") or "5432",
        dbname=os.environ.get("DB_NAME") or "bananabox",
        user=os.environ.get("DB_USER") or "bananabox",
        password=os.environ["DB_PASSWORD"],
        row_factory=dict_row,
    )


def migrate(con):
    """Werkt de database bij. Alles in een transactie: lukt iets niet, dan verandert er niets."""
    con.execute("SELECT pg_advisory_xact_lock(727274)")
    con.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
    row = con.execute("SELECT max(version) AS v FROM schema_version").fetchone()
    current = row["v"] or 0
    if current > len(MIGRATIONS):
        raise RuntimeError("De database is van een nieuwere versie van Bananabox. "
                           "Werk de app-container bij.")
    if current == len(MIGRATIONS):
        return
    if current:
        # Lukt de kopie niet (bijv. te weinig rechten), dan mag de app niet onbruikbaar worden;
        # de stappen zelf slagen of mislukken als geheel.
        con.execute("SAVEPOINT backup")
        try:
            backup(con, current)
        except psycopg.Error as error:
            con.execute("ROLLBACK TO SAVEPOINT backup")
            log.warning("Geen back-up gemaakt: %s", error)
    for statements in MIGRATIONS[current:]:
        for statement in statements:
            con.execute(statement)
    con.execute("INSERT INTO schema_version VALUES (%s)", (len(MIGRATIONS),))


def backup(con, version):
    """Kopieert alle tabellen naar een apart schema voordat er iets wijzigt."""
    schema = f"backup_v{version}"
    con.execute(f"CREATE SCHEMA {schema}")
    tables = con.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'").fetchall()
    for table in tables:
        name = table["tablename"]
        con.execute(f'CREATE TABLE {schema}."{name}" AS TABLE public."{name}"')
    log.info("Back-up van databaseversie %s staat in schema %s", version, schema)


def wait_and_migrate(attempts=60):
    if not os.environ.get("DB_PASSWORD"):
        raise RuntimeError("Vul het databasewachtwoord (DB_PASSWORD) in bij de container.")
    for attempt in range(attempts):
        try:
            with connect() as con:
                migrate(con)
            return
        except psycopg.OperationalError as error:
            log.warning("Database nog niet bereikbaar: %s", error)
            if attempt == attempts - 1:
                raise
            time.sleep(2)
