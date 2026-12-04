"""SQLite sans ORM : une connexion par requête, requêtes paramétrées, migrations additives."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    phase       TEXT NOT NULL DEFAULT 'lobby',     -- lobby | draw | vote | guess | end
    host_id     INTEGER,
    round       INTEGER NOT NULL DEFAULT 0,        -- n° de manche (une manche = un mot)
    theme       TEXT,
    word        TEXT,
    imposter_id INTEGER,                           -- obsolète (un seul imposteur) : remplacé par players.imposter
    turn        INTEGER NOT NULL DEFAULT 0,        -- n° du trait en cours dans la manche
    rounds      INTEGER NOT NULL DEFAULT 2,        -- tours de dessin de la manche (+1 par vote reporté)
    imposters   INTEGER NOT NULL DEFAULT 1,        -- choix de l'hôte : 1 à N-1 imposteurs, 0 = au hasard
    accused_id  INTEGER,
    guess       TEXT,
    winner      TEXT,                              -- imposter | players
    version     INTEGER NOT NULL DEFAULT 0,        -- +1 à chaque changement : déclenche l'envoi aux joueurs
    updated_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS players (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id  INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    token    TEXT NOT NULL,
    name     TEXT NOT NULL,
    color    INTEGER NOT NULL,                     -- 0..7, couleur foncée du joueur
    seat     INTEGER NOT NULL DEFAULT 0,           -- ordre de passage
    vote_id  INTEGER,
    postpone INTEGER NOT NULL DEFAULT 0,           -- 1 = veut reporter le vote
    imposter INTEGER NOT NULL DEFAULT 0,           -- 1 = imposteur de la manche en cours
    UNIQUE (game_id, token)
);
CREATE TABLE IF NOT EXISTS strokes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id   INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    player_id INTEGER NOT NULL,
    color     INTEGER NOT NULL,
    points    TEXT NOT NULL                        -- JSON [[x, y], …] en pixels du canevas
);
"""


def connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    # check_same_thread=False : FastAPI ouvre la connexion (dépendance) et l'utilise (route) sur deux fils différents
    conn = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """Dépendance FastAPI : conn=Depends(db.get_db)."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Plusieurs écritures liées : with db.transaction(conn): ..."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn: sqlite3.Connection) -> None:
    """Évolutions du schéma : uniquement ajouter (colonne absente, ligne absente). Jamais DROP ni RENAME.
    Chaque migration a son test dans tests/test_migration.py."""
    if "rounds" not in columns(conn, "games"):
        conn.execute("ALTER TABLE games ADD COLUMN rounds INTEGER NOT NULL DEFAULT 2")
    if "postpone" not in columns(conn, "players"):
        conn.execute("ALTER TABLE players ADD COLUMN postpone INTEGER NOT NULL DEFAULT 0")
    if "imposters" not in columns(conn, "games"):
        conn.execute("ALTER TABLE games ADD COLUMN imposters INTEGER NOT NULL DEFAULT 1")
    if "imposter" not in columns(conn, "players"):
        conn.execute("ALTER TABLE players ADD COLUMN imposter INTEGER NOT NULL DEFAULT 0")
        # les manches en cours pendant le déploiement gardent leur imposteur
        conn.execute("UPDATE players SET imposter = 1 WHERE id IN (SELECT imposter_id FROM games)")


def init() -> None:
    """Crée ou met à jour la base. Idempotent : lancé à chaque déploiement."""
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
    finally:
        conn.close()
