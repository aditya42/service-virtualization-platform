from __future__ import annotations

import asyncio
from typing import Iterable

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.entities import AuditEvent, FaultType, Scenario, ServiceDependency, ServiceMode


HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
}


def _filtered_headers(headers: Iterable[tuple[str, str]]) -> dict[str, str]:
    return {k: v for k, v in headers if k.lower() not in HOP_BY_HOP_HEADERS}


def _scenario_matches(scenario: Scenario, method: str, path: str) -> bool:
    method_match = scenario.match_method == "*" or scenario.match_method.upper() == method.upper()
    path_match = scenario.match_path == "*" or scenario.match_path == path
    return method_match and path_match


async def execute_virtualized_request(db: Session, service_key: str, path: str, request: Request) -> Response:
    service = db.scalar(
        select(ServiceDependency)
        .where(ServiceDependency.key == service_key)
        .options(joinedload(ServiceDependency.active_scenario))
    )
    if service is None or not service.enabled:
        raise HTTPException(status_code=404, detail=f"Service '{service_key}' is not virtualized or is disabled")

    if service.mode == ServiceMode.REAL:
        if not service.real_base_url:
            raise HTTPException(status_code=409, detail="REAL mode requires real_base_url")
        return await _forward_to_real(service, path, request)

    scenario = service.active_scenario
    if scenario is None:
        raise HTTPException(status_code=409, detail="No active scenario configured")

    if not _scenario_matches(scenario, request.method, f"/{path}" if path else "/"):
        matching = db.scalar(
            select(Scenario).where(
                Scenario.service_id == service.id,
                ((Scenario.match_method == "*") | (Scenario.match_method == request.method.upper())),
                ((Scenario.match_path == "*") | (Scenario.match_path == (f"/{path}" if path else "/"))),
            )
        )
        scenario = matching or scenario

    db.add(AuditEvent(
        service_key=service.key,
        action="VIRTUAL_REQUEST",
        details={"mode": service.mode.value, "scenario": scenario.key, "method": request.method, "path": path},
    ))
    db.commit()

    return await _render_scenario(service.mode, scenario)


async def _render_scenario(mode: ServiceMode, scenario: Scenario) -> Response:
    if scenario.delay_ms:
        await asyncio.sleep(scenario.delay_ms / 1000)

    if mode == ServiceMode.FAULT or scenario.fault_type != FaultType.NONE:
        if mode == ServiceMode.FAULT and scenario.fault_type == FaultType.NONE:
            return JSONResponse(
                {"error": "SIMULATED_DEPENDENCY_FAILURE", "scenario": scenario.key},
                status_code=503,
                headers={"x-virtualization-fault": "generic"},
            )
        if scenario.fault_type == FaultType.TIMEOUT:
            await asyncio.sleep(min(settings.request_timeout_seconds, 10.0))
            return JSONResponse({"error": "SIMULATED_TIMEOUT"}, status_code=504)
        if scenario.fault_type == FaultType.CONNECTION_RESET:
            return Response(status_code=503, headers={"x-virtualization-fault": "connection-reset"})
        if scenario.fault_type == FaultType.HTTP_ERROR:
            return JSONResponse(scenario.response_body, status_code=scenario.status_code, headers=scenario.response_headers)

    body = scenario.response_body
    if isinstance(body, (dict, list, int, float, bool)) or body is None:
        return JSONResponse(body, status_code=scenario.status_code, headers=scenario.response_headers)
    return Response(str(body), status_code=scenario.status_code, headers=scenario.response_headers)


async def _forward_to_real(service: ServiceDependency, path: str, request: Request) -> Response:
    body = await request.body()
    target = service.real_base_url.rstrip("/") + (f"/{path}" if path else "")
    if request.url.query:
        target += f"?{request.url.query}"

    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds, follow_redirects=False) as client:
        try:
            upstream = await client.request(
                request.method,
                target,
                content=body,
                headers=_filtered_headers(request.headers.items()),
            )
        except httpx.TimeoutException as exc:
            raise HTTPException(status_code=504, detail="Upstream service timed out") from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=f"Upstream service error: {exc}") from exc

    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=_filtered_headers(upstream.headers.items()),
        media_type=upstream.headers.get("content-type"),
    )
