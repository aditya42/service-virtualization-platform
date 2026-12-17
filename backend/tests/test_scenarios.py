import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from app.db import session
from app.models.entities import Revision
from app.services.seeds import seed_if_empty

STOCK = "/api/virtual/inventory/stock/SKU-100"
PAY = "/api/virtual/payment/authorize"
REQUEST = {
    "headers": {"X-Channel": "web"},
    "params": {"currency": "USD"},
    "json": {"amount": 49.99},
}


def test_catalog_and_seed_replay(client):
    result = client.get("/api/contracts/check").json()
    assert result["passed"] and result["checked"] == 17
    assert len({r["service"] for r in result["scenarios"]}) == 7
    assert all(row["status"] == "passed" for row in result["scenarios"])


@pytest.mark.parametrize(
    "change",
    [
        {"headers": {"x-channel": "phone"}},
        {"params": {"currency": "EUR"}},
        {"json": {"amount": 49.99, "extra": 1}},
        {"json": {"amount": "49.99"}},
        {"json": None, "content": b"not-json"},
    ],
)
def test_mismatches_do_not_consume_steps(client, choose, change):
    choose("payment", "retry-once")
    assert client.post(PAY, **(REQUEST | change)).status_code == 404
    assert client.get(PAY).status_code == 404
    assert client.post(PAY + "/unexpected", **REQUEST).status_code == 404
    first = client.post(PAY, **REQUEST)
    assert first.status_code == 503 and first.headers["Retry-After"] == "1"
    assert first.headers["x-svp-step"] == "1"
    assert client.post(PAY, **REQUEST).json()["status"] == "APPROVED"
    assert client.post(PAY, **REQUEST).headers["x-svp-step"] == "2"
    assert "49.99" not in client.get("/api/audit").text


def test_inventory_isolation_and_reset(client, choose):
    scenario = choose("inventory", "depletion")

    def read(session):
        return client.get(STOCK, headers={"X-SVP-Session": session}).json()["quantity"]

    assert [read("a") for _ in range(4)] == [5, 4, 0, 0]
    assert read("b") == 5
    assert client.post(f"/api/scenarios/{scenario['id']}/reset?session=a").is_success
    assert read("a") == 5 and read("b") == 4
    assert client.get(STOCK, headers={"X-SVP-Session": "invalid session"}).status_code == 400
    assert client.post(f"/api/scenarios/{scenario['id']}/reset").is_success
    assert read("b") == 5


def test_concurrent_requests_claim_distinct_steps(client, choose):
    choose("inventory", "depletion")
    with ThreadPoolExecutor(max_workers=6) as pool:
        responses = list(pool.map(lambda _: client.get(STOCK), range(6)))
    assert sorted(r.json()["quantity"] for r in responses) == [0, 0, 0, 0, 4, 5]


def test_edit_restores_without_rewriting_the_past(client, choose):
    original = choose("inventory", "depletion")
    url = f"/api/scenarios/{original['id']}"
    assert client.get(STOCK).json()["quantity"] == 5
    edit = client.patch(
        url,
        json={
            "expected_version": 1,
            "delay_ms": 0,
            "response_body": {"sku": "SKU-100", "available": True, "quantity": 42},
        },
    )
    assert edit.json()["version"] == 2
    response = client.get(STOCK)
    assert response.json()["quantity"] == 42 and response.headers["x-svp-version"] == "2"
    assert client.patch(url, json={"expected_version": 1, "delay_ms": 2}).status_code == 409
    history = client.get(url + "/versions").json()
    assert [r["version"] for r in history] == [2, 1]
    assert history[-1]["response_body"]["quantity"] == 5
    assert client.post(url + "/versions/1/restore?expected_version=1").status_code == 409
    assert client.post(url + "/versions/1/restore?expected_version=2").json()["version"] == 3
    assert client.get(STOCK).json()["quantity"] == 5
    assert client.post(url + "/versions/88/restore").status_code == 404
    assert "RESTORE" in client.get("/api/audit").text


@pytest.mark.parametrize(
    "change",
    [
        {"response_body": {"status": "APPROVED"}},
        {"status_code": 503},
        {"match_method": "GET"},
        {"contract": "decline"},
        {"sequence": [{"status_code": 200}]},
        {"delay_ms": None},
        {"delay_ms": 120000, "jitter_ms": 1},
        {"match_path": "relative"},
        {"response_headers": {"Content-Length": "99"}},
        {"response_headers": {"X-Test": "x\r\ny"}},
    ],
)
def test_invalid_edits_cannot_publish(client, choose, change):
    scenario = choose("payment", "success")
    url = f"/api/scenarios/{scenario['id']}"
    assert client.patch(url, json=change).status_code == 422
    assert len(client.get(url + "/versions").json()) == 1


def test_custom_service_latency_and_fault_controls(client):
    service = client.post("/api/services", json={"key": "billing", "name": "Billing"}).json()
    url = f"/api/services/{service['id']}"
    payload = {
        "key": "busy",
        "name": "Busy",
        "status_code": 429,
        "fault_type": "HTTP_ERROR",
        "delay_ms": 35,
        "jitter_ms": 5,
        "response_headers": {"Retry-After": "1"},
        "response_body": {"error": "THROTTLED"},
    }
    created = client.post(url + "/scenarios", json=payload)
    assert created.status_code == 201, created.text
    assert client.post(url + "/scenarios", json=payload).status_code == 409
    virtual = "/api/virtual/billing"
    start = time.monotonic()
    result = client.get(virtual)
    assert time.monotonic() - start >= 0.035
    assert result.status_code == 429 and result.headers["Retry-After"] == "1"
    event = client.get("/api/audit").json()[0]
    assert 35 <= event["details"]["delay_ms"] <= 40
    case = f"/api/scenarios/{created.json()['id']}"
    assert client.patch(case, json={"fault_type": "CONNECTION_RESET", "delay_ms": 0}).is_success
    assert client.post(virtual).headers["x-virtualization-fault"] == "connection-reset"
    assert client.patch(case, json={"fault_type": "TIMEOUT"}).is_success
    assert client.post(virtual).status_code == 504
    assert client.patch(case, json={"fault_type": "NONE"}).is_success
    assert client.post(url + "/activate", json={"mode": "FAULT"}).is_success
    assert client.post(virtual).status_code == 503
    assert client.get("/api/contracts/check").json()["scenarios"][-1]["status"] == "unbound"


def test_version_backfill_preserves_legacy_rows(client, choose):
    original = choose("inventory", "in-stock")
    with session.SessionLocal() as db:
        db.delete(db.get(Revision, (original["id"], 1)))
        db.commit()
        seed_if_empty(db)
        seed_if_empty(db)
    assert len(client.get(f"/api/scenarios/{original['id']}/versions").json()) == 1
    assert client.get(STOCK).json()["quantity"] == 25


def test_contract_gate_finds_stored_drift(client, choose):
    case = choose("payment", "success")
    with session.SessionLocal() as db:
        row = db.get(Revision, (case["id"], 1))
        row.definition = row.definition | {"response_body": {"status": "APPROVED"}}
        db.commit()
    report = client.get("/api/contracts/check").json()
    assert report["passed"] is False
    [failure] = [r for r in report["scenarios"] if r["status"] == "failed"]
    assert "required" in failure["errors"][0]


def test_custom_contract_binding_validates_each_save(client, choose):
    case = choose("payment", "success")
    url = f"/api/services/{case['service_id']}/scenarios"
    draft = {"key": "fast-success", "name": "Fast success", "contract": "success"}
    assert client.post(url, json=draft).status_code == 422
    created = client.post(url, json=draft | {"response_body": case["response_body"]})
    assert created.status_code == 201
    report = client.get("/api/contracts/check").json()
    assert report["passed"] and report["checked"] == 18
    assert (
        client.patch(
            f"/api/scenarios/{created.json()['id']}", json={"status_code": 204}
        ).status_code
        == 422
    )


def test_real_mode_preserves_query_and_strips_internal_session(client, monkeypatch):
    import httpx

    def reply(request):
        assert request.url == "https://inventory.test/v1/check?sku=123"
        assert request.headers["X-Channel"] == "web"
        assert "X-SVP-Session" not in request.headers
        assert request.content == b"example"
        return httpx.Response(201, json={"ok": True}, headers={"X-Receipt": "abc"})

    original = httpx.AsyncClient
    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kwargs: original(transport=httpx.MockTransport(reply), **kwargs),
    )
    service = client.post(
        "/api/services",
        json={
            "key": "warehouse",
            "name": "Warehouse",
            "real_base_url": "https://inventory.test/v1",
            "mode": "REAL",
        },
    )
    assert service.status_code == 201
    response = client.post(
        "/api/virtual/warehouse/check?sku=123",
        content=b"example",
        headers={"X-Channel": "web", "X-SVP-Session": "cart-a"},
    )
    assert response.status_code == 201 and response.headers["X-Receipt"] == "abc"
    assert response.json() == {"ok": True}
