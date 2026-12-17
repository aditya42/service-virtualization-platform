from __future__ import annotations

import asyncio
import random
import re
from collections.abc import Iterable

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AuditEvent, FaultType, ServiceDependency, ServiceMode
from app.schemas.api import ScenarioBase
from app.services import revisions
from app.services.behavior import matches, resolve

HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "host",
    "content-length",
    "x-svp-session",
}


def _filtered_headers(headers: Iterable[tuple[str, str]]) -> dict[str, str]:
    return {k: v for k, v in headers if k.lower() not in HOP_BY_HOP_HEADERS}


async def execute_virtualized_request(
    db: Session, service_key: str, path: str, request: Request
) -> Response:
    body = await request.body()
    service = db.scalar(select(ServiceDependency).where(ServiceDependency.key == service_key))
    if service is None or not service.enabled:
        raise HTTPException(404, f"Service '{service_key}' is not virtualized or is disabled")

    if service.mode == ServiceMode.REAL:
        if not service.real_base_url:
            raise HTTPException(409, "REAL mode requires real_base_url")
        return await _forward_to_real(service, path, request)
    if service.active_scenario_id is None:
        raise HTTPException(409, "No active scenario configured")

    revision = revisions.current(db, service.active_scenario_id)
    scenario = ScenarioBase.model_validate(revision.definition)
    version = revision.version
    session = request.headers.get("x-svp-session", "default")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", session):
        raise HTTPException(400, "Invalid X-SVP-Session")

    details = {
        "mode": service.mode.value,
        "scenario": scenario.key,
        "version": version,
        "method": request.method,
        "path": path,
    }
    if not matches(
        scenario, request.method, "/" + path, request.headers, request.query_params, body
    ):
        db.add(AuditEvent(service_key=service_key, action="NO_MATCH", details=details))
        db.commit()
        raise HTTPException(404, "Request did not match the active scenario")

    position = revisions.next_position(db, revision, session, len(scenario.steps))
    step = scenario.steps[position]
    reply = resolve(step, forced_fault=scenario.key if service.mode == ServiceMode.FAULT else None)
    delay = reply.delay + random.randint(0, reply.jitter)
    db.add(
        AuditEvent(
            service_key=service_key,
            action="VIRTUAL_REQUEST",
            details={**details, "step": position + 1, "status": reply.status, "delay_ms": delay},
        )
    )
    # Commit the transition and release the connection before simulating latency.
    db.commit()
    if delay:
        await asyncio.sleep(delay / 1000)

    headers = {**reply.headers, "X-SVP-Version": str(version), "X-SVP-Step": str(position + 1)}
    if reply.status in (204, 205, 304) or step.fault_type == FaultType.CONNECTION_RESET:
        return Response(status_code=reply.status, headers=headers)
    if isinstance(reply.body, str):
        return Response(reply.body, status_code=reply.status, headers=headers)
    return JSONResponse(reply.body, status_code=reply.status, headers=headers)


async def _forward_to_real(service: ServiceDependency, path: str, request: Request) -> Response:
    body = await request.body()
    target = service.real_base_url.rstrip("/") + (f"/{path}" if path else "")
    if request.url.query:
        target += f"?{request.url.query}"

    async with httpx.AsyncClient(
        timeout=settings.request_timeout_seconds, follow_redirects=False
    ) as client:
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
        headers=_filtered_headers(
            (k, v) for k, v in upstream.headers.items() if k.lower() != "content-encoding"
        ),
        media_type=upstream.headers.get("content-type"),
    )
