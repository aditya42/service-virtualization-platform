"""Only run against a fresh, disposable local stack. Each case activates its own scenario."""

import json
import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.services.contracts import CATALOG, check_reply

API = f"http://127.0.0.1:{int(os.getenv('SVP_PORT', '8000'))}/api"
WIREMOCK = f"http://127.0.0.1:{int(os.getenv('WIREMOCK_PORT', '8089'))}"
CASES = [(service, key) for service, spec in CATALOG.items() for key in spec["scenarios"]]


@pytest.fixture(scope="module")
def client():
    with httpx.Client(timeout=20, trust_env=False) as client:
        yield client


def checked(response):
    response.raise_for_status()
    return response.json()


@pytest.mark.parametrize(("service", "key"), CASES)
def test_native_and_wiremock_agree(client, service, key):
    target = next(s for s in checked(client.get(f"{API}/services")) if s["key"] == service)
    route = f"{API}/services/{target['id']}"
    cases = checked(client.get(route + "/scenarios"))
    case = next(s for s in cases if s["key"] == key)
    root = f"{API}/scenarios/{case['id']}"
    bundle = checked(client.get(root + "/wiremock"))
    checked(client.post(root + "/reset"))
    checked(client.post(route + "/activate", json={"mode": "MOCK", "scenario_id": case["id"]}))
    imported = client.post(WIREMOCK + "/__admin/mappings/import", json=bundle)
    assert imported.is_success, imported.text
    mappings = bundle["mappings"]
    if len(mappings) > 1:
        name = mappings[0]["scenarioName"]
        client.put(
            f"{WIREMOCK}/__admin/scenarios/{name}/state", json={"state": "Started"}
        ).raise_for_status()
    spec = CATALOG[service]
    request = spec["request"]
    native = f"{API}/virtual/{service}" + request["path"]
    remote = f"{WIREMOCK}/svp/{case['id']}/v{case['version']}" + request["path"]
    options = {
        "headers": request.get("headers"),
        "params": request.get("query"),
        "json": request.get("json"),
    }
    if key == "retry-once":
        for url in (native, remote):
            for mismatch in [{"headers": {}}, {"params": {}}, {"json": {"amount": 3}}]:
                assert client.post(url, **(options | mismatch)).status_code == 404
    expected = spec["scenarios"][key]
    # A terminal response must repeat instead of falling back to the first step.
    for index in range(len(expected) + int(len(expected) > 1)):
        position = min(index, len(expected) - 1)
        actual = []
        for url in (native, remote):
            response = client.request(request["method"], url, **options)
            assert response.headers["X-SVP-Step"] == str(position + 1)
            assert response.headers["X-SVP-Version"] == str(case["version"])
            assert not check_reply(
                expected[position], response.status_code, response.headers, response.json()
            )
            actual.append((response.status_code, response.json()))
        assert actual[0] == actual[1]


def test_contract_summary(client):
    data = checked(client.get(API + "/contracts/check"))
    assert data["passed"] and data["checked"] == len(CASES)


def test_cli_versioned_import_and_restore(client):
    script = Path(__file__).resolve().parents[2] / "cli" / "svp.py"

    def svp(*args):
        return subprocess.check_output(
            [sys.executable, str(script), *args],
            text=True,
            env={
                **os.environ,
                "SVP_URL": API,
                "WIREMOCK_URL": WIREMOCK,
                "NO_PROXY": "127.0.0.1",
                "no_proxy": "127.0.0.1",
            },
        ).strip()

    case = ("inventory", "depletion")
    original = json.loads(svp("versions", *case))[0]
    version = original["version"]
    url = f"{API}/scenarios/{original['id']}"
    edit = {"expected_version": version, "delay_ms": 33}
    updated = checked(client.patch(url, json=edit))
    assert updated["version"] == version + 1
    assert client.patch(url, json=edit).status_code == 409
    svp("mock", *case)
    svp("reset", *case, "--session", "cart")
    native = client.get(API + "/virtual/inventory/stock/SKU-100", headers={"X-SVP-Session": "cart"})
    assert native.headers["X-SVP-Version"] == str(version + 1)
    remote = svp("wiremock", *case, "--version", str(version + 1))
    assert remote == f"{WIREMOCK}/svp/{original['id']}/v{version + 1}"
    assert checked(client.get(remote + "/stock/SKU-100")) == checked(native)
    restored = json.loads(svp("restore", *case, str(version)))
    assert restored["delay_ms"] == original["delay_ms"]
    assert restored["version"] == version + 2
    assert json.loads(svp("check"))["passed"]


def test_payment_recovery(client):
    import time
    from uuid import uuid4

    from payment_probe import PaymentProbe

    service = next(s for s in checked(client.get(API + "/services")) if s["key"] == "payment")
    route = f"{API}/services/{service['id']}"
    cases = {s["key"]: s for s in checked(client.get(route + "/scenarios"))}

    def activate(key):
        checked(client.post(route + "/activate", json={"mode": "MOCK", "scenario_id": cases[key]["id"]}))

    probe = PaymentProbe(client, API)
    key = str(uuid4())
    activate("timeout")
    assert probe.authorize(key) == "PENDING"
    assert probe.history == ["timeout"] * 3
    assert probe.authorize(str(uuid4())) == "PENDING"
    assert len(probe.history) == 3
    assert not probe.receipts

    # One half-open call can still fail. The next attempt must wait again.
    time.sleep(2.05)
    assert probe.authorize(key) == "PENDING"
    assert len(probe.history) == 4
    activate("success")
    start = time.monotonic()
    time.sleep(2.05)
    assert probe.authorize(key) == "APPROVED"
    recovery_ms = round((time.monotonic() - start) * 1000)
    assert probe.open_until is None and recovery_ms < 5000
    assert probe.authorize(key) == "APPROVED"
    assert probe.history == ["timeout"] * 4 + [200]
    assert probe.receipts == {key: "APPROVED"}

    activate("decline")
    assert probe.authorize(str(uuid4())) == "DECLINED"
    assert probe.history[5:] == [402]
    activate("retry-once")
    start = time.monotonic()
    assert probe.authorize(str(uuid4())) == "APPROVED"
    assert time.monotonic() - start >= 1
    assert probe.history[6:] == [503, 200]

    # Force a slow successful reply, independent of the explicit TIMEOUT fault.
    case = cases["success"]
    url = f"{API}/scenarios/{case['id']}"
    updated = checked(client.patch(url, json={"expected_version": case["version"], "delay_ms": 1200}))
    slow = PaymentProbe(client, API)
    session = str(uuid4())
    try:
        activate("success")
        assert slow.authorize(session) == "PENDING"
        assert slow.history == ["timeout"] * 3
    finally:
        checked(client.patch(url, json={"expected_version": updated["version"], "delay_ms": case["delay_ms"]}))
    time.sleep(2.05)
    assert slow.authorize(session) == "APPROVED"
    assert slow.history[-1] == 200
    evidence = Path("reports/payment-recovery.json")
    evidence.parent.mkdir(exist_ok=True)
    evidence.write_text(json.dumps({
        "recoveryMs": recovery_ms, "attempts": probe.history, "latencyAttempts": slow.history,
        "checkoutDecisions": len(probe.receipts), "slowCheckoutDecisions": len(slow.receipts),
    }, indent=2) + "\n")
