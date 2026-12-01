import sqlite3

from app import config, db

OLD_SCHEMA = """
CREATE TABLE games (id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE,
  phase TEXT NOT NULL DEFAULT 'lobby', host_id INTEGER, round INTEGER NOT NULL DEFAULT 0, theme TEXT, word TEXT,
  imposter_id INTEGER, turn INTEGER NOT NULL DEFAULT 0, accused_id INTEGER, guess TEXT, winner TEXT,
  version INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT (datetime('now')));
CREATE TABLE players (id INTEGER PRIMARY KEY AUTOINCREMENT,
  game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE, token TEXT NOT NULL, name TEXT NOT NULL,
  color INTEGER NOT NULL, seat INTEGER NOT NULL DEFAULT 0, vote_id INTEGER, UNIQUE (game_id, token));
INSERT INTO games(code, phase, turn) VALUES ('ABC234', 'draw', 3);
INSERT INTO players(game_id, token, name, color) VALUES (1, 't', 'Alice', 0);
"""


def test_migration_from_first_schema(tmp_path, monkeypatch):
    """Base de la première version (sans rounds ni postpone) : colonnes ajoutées, rien de perdu."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    old = sqlite3.connect(tmp_path / "inkpostor.sqlite3")
    old.executescript(OLD_SCHEMA)
    old.close()
    db.init()
    db.init()  # relancé à chaque démarrage, par chaque instance
    conn = db.connect()
    assert tuple(conn.execute("SELECT code, phase, turn, rounds FROM games").fetchone()) == ("ABC234", "draw", 3, 2)
    assert tuple(conn.execute("SELECT name, postpone FROM players").fetchone()) == ("Alice", 0)
    conn.close()
