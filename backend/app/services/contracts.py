"""Independent, source-controlled API examples and response JSON Schemas."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator
from starlette.datastructures import Headers, QueryParams

from app.schemas.api import ScenarioBase
from app.services.behavior import matches, resolve

CATALOG = json.loads((Path(__file__).parents[1] / "contracts.json").read_text())
for service in CATALOG.values():
    for responses in service["scenarios"].values():
        for response in responses:
            Draft202012Validator.check_schema(response["schema"])


def check_reply(expected: dict, status: int, headers: dict, body) -> list[str]:
    problems = []
    if status != expected["status"]:
        problems.append(f"Expected HTTP {expected['status']}, got {status}")
    normalized = {name.lower(): value for name, value in headers.items()}
    for key, value in expected.get("headers", {}).items():
        if normalized.get(key.lower()) != value:
            problems.append(f"Expected response header {key}")
    for issue in Draft202012Validator(expected["schema"]).iter_errors(body):
        problems.append(f"{issue.json_path} violates {issue.validator}")
    return problems


def inspect_contract(service: str, scenario: ScenarioBase) -> dict:
    spec = CATALOG.get(service, {})
    cases = spec.get("scenarios", {})
    pinned = scenario.key if scenario.key in cases else None
    binding = scenario.contract or pinned
    errors = []
    if not binding:
        return {"key": scenario.key, "contract": None, "status": "unbound", "errors": []}
    if binding not in cases or (pinned and binding != pinned):
        errors.append("Unknown or conflicting contract for this service")
    else:
        request = spec["request"]
        if not matches(
            scenario,
            request["method"],
            request["path"],
            Headers(request.get("headers")),
            QueryParams(request.get("query", {})),
            json.dumps(request.get("json")).encode(),
        ):
            errors.append("Contract request example would not match")
        responses = cases[binding]
        if len(scenario.steps) != len(responses):
            errors.append(f"Expected {len(responses)} response steps")
        for i, (step, expected) in enumerate(zip(scenario.steps, responses, strict=False), 1):
            reply = resolve(step)
            errors.extend(
                f"Step {i} · {error}"
                for error in check_reply(expected, reply.status, reply.headers, reply.body)
            )
    return {
        "key": scenario.key,
        "contract": binding,
        "status": "failed" if errors else "passed",
        "errors": errors,
    }
