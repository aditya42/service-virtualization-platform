"""Common request and response rules for native execution and WireMock exports."""

import json
from dataclasses import dataclass
from typing import Any

from app.core.config import settings
from app.models.entities import FaultType
from app.schemas.api import ResponseStep, ScenarioBase


def matches(scenario: ScenarioBase, method: str, path: str, headers, query, body: bytes) -> bool:
    if scenario.match_method not in ("*", method) or scenario.match_path not in ("*", path):
        return False
    if any(headers.get(k) != v for k, v in scenario.match_headers.items()):
        return False
    if any(v not in query.getlist(k) for k, v in scenario.match_query.items()):
        return False
    if scenario.match_json is None:
        return True
    try:
        received = json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        return False
    return equal_json(scenario.match_json, received)


def equal_json(expected: Any, actual: Any) -> bool:
    # Python treats booleans as integers. JSON distinguishes them.
    if isinstance(expected, dict):
        return (
            isinstance(actual, dict)
            and expected.keys() == actual.keys()
            and all(equal_json(v, actual[k]) for k, v in expected.items())
        )
    if isinstance(expected, list):
        return (
            isinstance(actual, list)
            and len(expected) == len(actual)
            and all(equal_json(x, y) for x, y in zip(expected, actual, strict=True))
        )
    return isinstance(expected, bool) == isinstance(actual, bool) and expected == actual


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: Any
    delay: int
    jitter: int


def resolve(step: ResponseStep, *, forced_fault: str | None = None) -> Reply:
    status, headers = step.status_code, dict(step.response_headers)
    body, delay = step.response_body, step.delay_ms
    if step.fault_type == FaultType.TIMEOUT:
        delay += int(min(settings.request_timeout_seconds, 10) * 1000)
        status, body = 504, {"error": "SIMULATED_TIMEOUT"}
    elif step.fault_type == FaultType.CONNECTION_RESET:
        status, body = 503, None
        headers["x-virtualization-fault"] = "connection-reset"
    elif forced_fault and step.fault_type == FaultType.NONE:
        status, body = 503, {"error": "SIMULATED_DEPENDENCY_FAILURE", "scenario": forced_fault}
        headers["x-virtualization-fault"] = "generic"
    return Reply(status, headers, body, delay, step.jitter_ms)
