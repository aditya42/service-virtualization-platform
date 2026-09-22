import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["DATABASE_URL"] = "sqlite+pysqlite:////tmp/svp-pytest.db"
os.environ["REQUEST_TIMEOUT_SECONDS"] = "0.01"

DB_FILE = Path("/tmp/svp-pytest.db")
if DB_FILE.exists():
    DB_FILE.unlink()

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def test_seed_and_mock_activation():
    with TestClient(app) as client:
        services = client.get("/api/services")
        assert services.status_code == 200
        assert len(services.json()) == 7

        payment = next(item for item in services.json() if item["key"] == "payment")
        scenarios = client.get(f"/api/services/{payment['id']}/scenarios").json()
        decline = next(item for item in scenarios if item["key"] == "decline")

        activated = client.post(
            f"/api/services/{payment['id']}/activate",
            json={"mode": "MOCK", "scenario_id": decline["id"]},
        )
        assert activated.status_code == 200
        assert activated.json()["active_scenario"]["key"] == "decline"

        response = client.post("/api/virtual/payment/authorize", json={"amount": 49.99})
        assert response.status_code == 402
        assert response.json()["status"] == "DECLINED"


def test_real_mode_requires_upstream():
    with TestClient(app) as client:
        inventory = next(item for item in client.get("/api/services").json() if item["key"] == "inventory")
        response = client.post(
            f"/api/services/{inventory['id']}/activate",
            json={"mode": "REAL", "scenario_id": inventory["active_scenario_id"]},
        )
        assert response.status_code == 409
