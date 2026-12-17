"""Compile a revision into an importable WireMock 3 stub bundle."""

import json
from uuid import NAMESPACE_URL, uuid5

from app.models.entities import FaultType
from app.schemas.api import ScenarioRead
from app.services.behavior import resolve


def bundle(scenario: ScenarioRead) -> dict:
    prefix = f"/svp/{scenario.id}/v{scenario.version}"
    request = {"method": "ANY" if scenario.match_method == "*" else scenario.match_method}
    if scenario.match_path == "*":
        request["urlPathPattern"] = prefix + "(/.*)?"
    else:
        request["urlPath"] = prefix + scenario.match_path
    for key, rules in (
        ("headers", scenario.match_headers),
        ("queryParameters", scenario.match_query),
    ):
        if rules:
            request[key] = {k: {"equalTo": v} for k, v in rules.items()}
    if scenario.match_json is not None:
        request["bodyPatterns"] = [{"equalToJson": json.dumps(scenario.match_json)}]

    mappings = []
    for index, step in enumerate(scenario.steps, 1):
        reply = resolve(step)
        headers = {
            **reply.headers,
            "X-SVP-Version": str(scenario.version),
            "X-SVP-Step": str(index),
        }
        response = {"status": reply.status, "headers": headers}
        if step.fault_type == FaultType.CONNECTION_RESET:
            response = {"fault": "CONNECTION_RESET_BY_PEER"}
        elif reply.status not in (204, 205, 304):
            if isinstance(reply.body, str):
                response["body"] = reply.body
            else:
                response["body"] = json.dumps(reply.body)
                if not any(k.lower() == "content-type" for k in headers):
                    headers["Content-Type"] = "application/json"
        if reply.jitter:
            response["delayDistribution"] = {
                "type": "uniform",
                "lower": reply.delay,
                "upper": reply.delay + reply.jitter,
            }
        elif reply.delay:
            response["fixedDelayMilliseconds"] = reply.delay
        mapping = {
            "id": str(uuid5(NAMESPACE_URL, f"{prefix}/step/{index}")),
            "name": f"{scenario.key} step {index}",
            "request": request,
            "response": response,
        }
        if len(scenario.steps) > 1:
            mapping["scenarioName"] = f"svp-{scenario.id}-v{scenario.version}"
            mapping["requiredScenarioState"] = "Started" if index == 1 else f"step-{index}"
            if index < len(scenario.steps):
                mapping["newScenarioState"] = f"step-{index + 1}"
        mappings.append(mapping)
    return {
        "mappings": mappings,
        "importOptions": {"duplicatePolicy": "OVERWRITE", "deleteAllNotInImport": False},
    }
