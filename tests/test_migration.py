from app import config, db


def test_init_keeps_data(tmp_path, monkeypatch):
    """init() relancé (chaque démarrage, chaque instance) ne perd rien."""
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init()
    conn = db.connect()
    conn.execute("INSERT INTO games(code) VALUES ('ABC234')")
    conn.close()
    db.init()
    conn = db.connect()
    assert conn.execute("SELECT code, phase, version FROM games").fetchone()[:] == ("ABC234", "lobby", 0)
    conn.close()
