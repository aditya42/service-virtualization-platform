def test_seed_and_mock_activation(client):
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


def test_real_mode_requires_upstream(client):
    inventory = next(
        item for item in client.get("/api/services").json() if item["key"] == "inventory"
    )
    response = client.post(
        f"/api/services/{inventory['id']}/activate",
        json={"mode": "REAL", "scenario_id": inventory["active_scenario_id"]},
    )
    assert response.status_code == 409
