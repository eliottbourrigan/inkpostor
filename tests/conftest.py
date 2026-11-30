import pytest
from fastapi.testclient import TestClient

from app import config, db
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    db.init()
    return TestClient(app)


@pytest.fixture
def make_client(client):
    """Un navigateur par joueur (cookies séparés), même application."""
    return lambda: TestClient(app)
