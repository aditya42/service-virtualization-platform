import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["DATABASE_URL"] = "sqlite+pysqlite://"
os.environ["REQUEST_TIMEOUT_SECONDS"] = "0.02"

from app import main
from app.db import session


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite+pysqlite:///{tmp_path / 'svp.db'}")
    factory = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(main, "SessionLocal", factory)
    monkeypatch.setattr(session, "SessionLocal", factory)
    with TestClient(main.app) as client:
        yield client
    engine.dispose()


@pytest.fixture
def choose(client):
    def activate(service, key, mode="MOCK"):
        target = next(s for s in client.get("/api/services").json() if s["key"] == service)
        url = f"/api/services/{target['id']}"
        case = next(s for s in client.get(url + "/scenarios").json() if s["key"] == key)
        result = client.post(url + "/activate", json={"mode": mode, "scenario_id": case["id"]})
        assert result.status_code == 200, result.text
        return result.json()["active_scenario"]

    return activate
