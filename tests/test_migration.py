"""Une migration ne perd jamais de données : on part de l'ancien schéma, on lance init(), on vérifie.
Ajouter un test ici pour chaque évolution de db._migrate()."""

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
INSERT INTO games(code, phase, turn, imposter_id) VALUES ('ABC234', 'draw', 3, 2);
INSERT INTO players(game_id, token, name, color) VALUES (1, 't', 'Alice', 0), (1, 'u', 'Bob', 1);
"""


def test_migration_from_first_schema(tmp_path, monkeypatch):
    """Base de la première version (un seul imposteur, sans rounds ni postpone) : colonnes ajoutées, rien de perdu,
    et la manche en cours garde son imposteur."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "ancien.sqlite3")
    old = sqlite3.connect(config.DB_PATH)
    old.executescript(OLD_SCHEMA)
    old.close()
    db.init()
    db.init()  # relancé à chaque déploiement
    conn = db.connect()
    g = conn.execute("SELECT code, phase, turn, rounds, imposters FROM games").fetchone()
    assert tuple(g) == ("ABC234", "draw", 3, 2, 1)
    players = conn.execute("SELECT name, postpone, imposter FROM players ORDER BY id").fetchall()
    assert [tuple(p) for p in players] == [("Alice", 0, 0), ("Bob", 0, 1)]
    conn.close()
