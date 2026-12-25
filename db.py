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
        # Lukt de kopie niet (bijv. te weinig rechten), dan mag de app niet onbruikbaar worden
        # door een stap die alleen iets toevoegt.
        con.execute("SAVEPOINT backup")
        try:
            backup(con, current)
        except psycopg.Error as error:
            if not all(s.lstrip().startswith("CREATE") for m in MIGRATIONS[current:] for s in m):
                raise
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
