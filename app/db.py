import sqlite3
from contextlib import contextmanager

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS games (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  code TEXT NOT NULL UNIQUE,
  phase TEXT NOT NULL DEFAULT 'lobby',          -- lobby | draw | vote | guess | end
  host_id INTEGER,
  round INTEGER NOT NULL DEFAULT 0,             -- n° de manche (une manche = un mot)
  theme TEXT, word TEXT,
  imposter_id INTEGER,
  turn INTEGER NOT NULL DEFAULT 0,              -- n° du trait en cours dans la manche
  rounds INTEGER NOT NULL DEFAULT 2,            -- tours de dessin de la manche (+1 par vote reporté)
  accused_id INTEGER,
  guess TEXT,
  winner TEXT,                                  -- imposter | players
  version INTEGER NOT NULL DEFAULT 0,           -- +1 à chaque changement : déclenche l'envoi aux joueurs
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS players (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
  token TEXT NOT NULL,
  name TEXT NOT NULL,
  color INTEGER NOT NULL,                       -- 0..7, couleur foncée du joueur
  seat INTEGER NOT NULL DEFAULT 0,              -- ordre de passage
  vote_id INTEGER,
  postpone INTEGER NOT NULL DEFAULT 0,          -- 1 = veut reporter le vote
  UNIQUE (game_id, token)
);
CREATE TABLE IF NOT EXISTS strokes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
  player_id INTEGER NOT NULL,
  color INTEGER NOT NULL,
  points TEXT NOT NULL                          -- JSON [[x, y], …] en pixels du canevas
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DATA_DIR / "inkpostor.sqlite3", timeout=5,
                           isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init() -> None:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    """Migrations additives uniquement (ALTER TABLE … ADD COLUMN si absente)."""
    for table, column, ddl in [("games", "rounds", "INTEGER NOT NULL DEFAULT 2"),
                               ("players", "postpone", "INTEGER NOT NULL DEFAULT 0")]:
        if column not in {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def get_db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: sqlite3.Connection):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    conn.execute("COMMIT")
