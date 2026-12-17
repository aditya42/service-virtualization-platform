#!/usr/bin/env python3
"""Small dependency-free CLI for the Service Virtualization Platform."""

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request

BASE = os.getenv("SVP_URL", "http://localhost:8000/api").rstrip("/")


def call(path: str, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        message = exc.read().decode() or str(exc)
        raise SystemExit(f"HTTP {exc.code}: {message}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach SVP at {BASE}: {exc.reason}") from exc


def services():
    return call("/services")


def find_service(key: str):
    match = next((service for service in services() if service["key"] == key), None)
    if not match:
        raise SystemExit(f"Unknown service: {key}")
    return match


def find_scenario(service_id: int, key: str):
    scenarios = call(f"/services/{service_id}/scenarios")
    match = next((scenario for scenario in scenarios if scenario["key"] == key), None)
    if not match:
        known = ", ".join(item["key"] for item in scenarios)
        raise SystemExit(f"Unknown scenario '{key}'. Available: {known}")
    return match


def activate(service_key: str, mode: str, scenario_key: str | None = None):
    service = find_service(service_key)
    scenario_id = service.get("active_scenario_id")
    if scenario_key:
        scenario_id = find_scenario(service["id"], scenario_key)["id"]
    updated = call(
        f"/services/{service['id']}/activate",
        "POST",
        {"mode": mode, "scenario_id": scenario_id},
    )
    scenario_name = (updated.get("active_scenario") or {}).get("name", "-")
    print(f"{updated['key']}: {updated['mode']} / {scenario_name}")
    print(f"endpoint: {BASE}/virtual/{updated['key']}")


def publish(bundle, scenario_id, version):
    host = os.getenv("WIREMOCK_URL", "http://127.0.0.1:8089").rstrip("/")
    req = urllib.request.Request(
        f"{host}/__admin/mappings/import",
        data=json.dumps(bundle).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10):
            print(f"{host}/svp/{scenario_id}/v{version}")
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"WireMock rejected the import (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"WireMock unavailable at {host}") from exc


def main():
    parser = argparse.ArgumentParser(prog="svp", description="Control virtualized dependencies")
    sub = parser.add_subparsers(dest="command", required=True)

    mock = sub.add_parser("mock", help="Activate a mock scenario")
    mock.add_argument("service")
    mock.add_argument("scenario")

    real = sub.add_parser("real", help="Route to the real upstream")
    real.add_argument("service")

    fault = sub.add_parser(
        "fault", help="Inject a fault; optional scenario selects a specific fault"
    )
    fault.add_argument("service")
    fault.add_argument("scenario", nargs="?")

    for name in ("versions", "restore", "reset", "wiremock"):
        command = sub.add_parser(name)
        command.add_argument("service")
        command.add_argument("scenario")
        if name == "restore":
            command.add_argument("version", type=int)
        if name == "reset":
            command.add_argument("--session")
        if name == "wiremock":
            command.add_argument("--version", type=int)
            command.add_argument("--export-only", action="store_true")
    sub.add_parser("check", help="Check all contract-bound scenarios")
    sub.add_parser("list", help="List current service modes")

    args = parser.parse_args()
    if args.command == "check":
        result = call("/contracts/check")
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["passed"] else 1)
    if args.command in ("versions", "restore", "reset", "wiremock"):
        service = find_service(args.service)
        scenario = find_scenario(service["id"], args.scenario)
        path = f"/scenarios/{scenario['id']}"
        if args.command == "versions":
            print(json.dumps(call(path + "/versions"), indent=2))
        elif args.command == "restore":
            route = f"{path}/versions/{args.version}/restore?expected_version={scenario['version']}"
            print(json.dumps(call(route, "POST"), indent=2))
        elif args.command == "reset":
            suffix = "?" + urllib.parse.urlencode({"session": args.session}) if args.session else ""
            print(call(path + "/reset" + suffix, "POST"))
        else:
            version = args.version if args.version is not None else scenario["version"]
            bundle = call(f"{path}/wiremock?version={version}")
            if args.export_only:
                print(json.dumps(bundle, indent=2))
            else:
                publish(bundle, scenario["id"], version)
        return
    if args.command == "mock":
        activate(args.service, "MOCK", args.scenario)
    elif args.command == "real":
        activate(args.service, "REAL")
    elif args.command == "fault":
        activate(args.service, "FAULT", args.scenario)
    else:
        for service in services():
            scenario = (service.get("active_scenario") or {}).get("key", "-")
            print(f"{service['key']:<16} {service['mode']:<6} {scenario}")


if __name__ == "__main__":
    main()
