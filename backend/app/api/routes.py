from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models.entities import AuditEvent, Revision, Scenario, ServiceDependency
from app.schemas.api import (
    ActivationRequest,
    AuditRead,
    ScenarioBase,
    ScenarioCreate,
    ScenarioRead,
    ScenarioUpdate,
    ServiceCreate,
    ServiceRead,
    ServiceUpdate,
)
from app.services import revisions
from app.services.contracts import CATALOG, inspect_contract
from app.services.proxy import execute_virtualized_request
from app.services.wiremock import bundle

router = APIRouter()


def _service_read(db: Session, service: ServiceDependency) -> ServiceRead:
    data = ServiceRead.model_validate(service)
    data.scenario_count = (
        db.scalar(select(func.count(Scenario.id)).where(Scenario.service_id == service.id)) or 0
    )
    if service.active_scenario:
        data.active_scenario = revisions.view(
            service.active_scenario, revisions.current(db, service.active_scenario_id)
        )
    return data


def _scenario(db, scenario_id, *, for_update=False):
    scenario = db.get(Scenario, scenario_id, with_for_update=for_update)
    if scenario is None:
        raise HTTPException(404, "Scenario not found")
    return scenario


def _check_version(row, expected):
    if expected is not None and expected != row.version:
        raise HTTPException(409, "A newer scenario version exists. Refresh before saving.")


@router.get("/contracts/check")
def check_contracts(db: Session = Depends(get_db)):
    reports = []
    seen = set()
    for scenario in db.scalars(
        select(Scenario).options(joinedload(Scenario.service)).order_by(Scenario.id)
    ):
        key = scenario.service.key
        row = revisions.current(db, scenario.id)
        report = inspect_contract(key, ScenarioBase.model_validate(row.definition))
        seen.add((key, scenario.key))
        reports.append({"service": key, "id": scenario.id, "version": row.version, **report})
    for key, spec in CATALOG.items():
        for case in spec["scenarios"]:
            if (key, case) not in seen:
                reports.append(
                    {
                        "service": key,
                        "key": case,
                        "status": "failed",
                        "errors": ["Scenario missing"],
                    }
                )
    return {
        "passed": all(r["status"] != "failed" for r in reports),
        "checked": sum(r["status"] != "unbound" for r in reports),
        "scenarios": reports,
    }


@router.get("/health")
def health():
    return {"status": "UP"}


@router.get("/services", response_model=list[ServiceRead])
def list_services(db: Session = Depends(get_db)):
    services = db.scalars(
        select(ServiceDependency)
        .options(joinedload(ServiceDependency.active_scenario))
        .order_by(ServiceDependency.name)
    ).all()
    return [_service_read(db, service) for service in services]


@router.post("/services", response_model=ServiceRead, status_code=201)
def create_service(payload: ServiceCreate, db: Session = Depends(get_db)):
    if db.scalar(select(ServiceDependency).where(ServiceDependency.key == payload.key)):
        raise HTTPException(status_code=409, detail="Service key already exists")
    service = ServiceDependency(**payload.model_dump())
    db.add(service)
    db.commit()
    db.refresh(service)
    return _service_read(db, service)


@router.patch("/services/{service_id}", response_model=ServiceRead)
def update_service(service_id: int, payload: ServiceUpdate, db: Session = Depends(get_db)):
    service = db.get(ServiceDependency, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(service, key, value)
    db.commit()
    db.refresh(service)
    return _service_read(db, service)


@router.get("/services/{service_id}/scenarios", response_model=list[ScenarioRead])
def list_scenarios(service_id: int, db: Session = Depends(get_db)):
    scenarios = db.scalars(
        select(Scenario).where(Scenario.service_id == service_id).order_by(Scenario.name)
    )
    return [revisions.view(s, revisions.current(db, s.id)) for s in scenarios]


@router.post("/services/{service_id}/scenarios", response_model=ScenarioRead, status_code=201)
def create_scenario(service_id: int, payload: ScenarioCreate, db: Session = Depends(get_db)):
    service = db.get(ServiceDependency, service_id, with_for_update=True)
    if not service:
        raise HTTPException(404, "Service not found")
    if db.scalar(
        select(Scenario.id).where(Scenario.service_id == service_id, Scenario.key == payload.key)
    ):
        raise HTTPException(409, "Scenario key already exists for this service")
    scenario = Scenario(service=service)
    db.add(scenario)
    if service.active_scenario_id is None:
        service.active_scenario = scenario
    return revisions.save(db, scenario, payload, previous=0)


@router.patch("/scenarios/{scenario_id}", response_model=ScenarioRead)
def update_scenario(scenario_id: int, payload: ScenarioUpdate, db: Session = Depends(get_db)):
    scenario = _scenario(db, scenario_id, for_update=True)
    old = revisions.current(db, scenario_id)
    _check_version(old, payload.expected_version)
    changes = payload.model_dump(exclude_unset=True, exclude={"expected_version"})
    try:
        definition = ScenarioBase.model_validate(old.definition | changes)
    except ValidationError as error:
        raise HTTPException(422, error.errors()[0]["msg"]) from error
    return revisions.save(db, scenario, definition, previous=old.version)


@router.get("/scenarios/{scenario_id}/versions", response_model=list[ScenarioRead])
def versions(scenario_id: int, db: Session = Depends(get_db)):
    scenario = _scenario(db, scenario_id)
    rows = db.scalars(
        select(Revision)
        .where(Revision.scenario_id == scenario_id)
        .order_by(Revision.version.desc())
    )
    return [revisions.view(scenario, row) for row in rows]


@router.post("/scenarios/{scenario_id}/versions/{version}/restore", response_model=ScenarioRead)
def restore(
    scenario_id: int,
    version: int,
    expected_version: int | None = None,
    db: Session = Depends(get_db),
):
    scenario = _scenario(db, scenario_id, for_update=True)
    latest = revisions.current(db, scenario_id)
    _check_version(latest, expected_version)
    source = revisions.current(db, scenario_id, version)
    return revisions.save(
        db,
        scenario,
        ScenarioBase.model_validate(source.definition),
        previous=latest.version,
        restored_from=version,
    )


@router.post("/scenarios/{scenario_id}/reset")
def reset(
    scenario_id: int,
    session: str | None = Query(None, pattern=r"^[a-zA-Z0-9_.-]{1,64}$"),
    db: Session = Depends(get_db),
):
    scenario = _scenario(db, scenario_id)
    revisions.clear_positions(db, scenario_id, session)
    db.add(
        AuditEvent(
            service_key=scenario.service.key,
            action="RESET",
            details={"scenario": scenario.key, "scope": "session" if session else "all"},
        )
    )
    db.commit()
    return {"reset": True}


@router.get("/scenarios/{scenario_id}/wiremock")
def export_wiremock(scenario_id: int, version: int | None = None, db: Session = Depends(get_db)):
    scenario = _scenario(db, scenario_id)
    return bundle(revisions.view(scenario, revisions.current(db, scenario_id, version)))


@router.post("/services/{service_id}/activate", response_model=ServiceRead)
def activate(service_id: int, payload: ActivationRequest, db: Session = Depends(get_db)):
    service = db.get(ServiceDependency, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")

    if payload.mode.value == "REAL" and not service.real_base_url:
        raise HTTPException(status_code=409, detail="REAL mode requires real_base_url")

    if payload.scenario_id is not None:
        scenario = db.get(Scenario, payload.scenario_id)
        if not scenario or scenario.service_id != service.id:
            raise HTTPException(status_code=400, detail="Scenario does not belong to service")
        service.active_scenario_id = payload.scenario_id

    service.mode = payload.mode
    db.add(
        AuditEvent(
            service_key=service.key,
            action="ACTIVATE",
            details={"mode": payload.mode.value, "scenario_id": service.active_scenario_id},
        )
    )
    db.commit()
    db.refresh(service)
    service = db.scalar(
        select(ServiceDependency)
        .where(ServiceDependency.id == service.id)
        .options(joinedload(ServiceDependency.active_scenario))
    )
    return _service_read(db, service)


@router.get("/audit", response_model=list[AuditRead])
def list_audit(limit: int = 50, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 200))
    return db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit)).all()


@router.api_route(
    "/virtual/{service_key}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def virtual_root(service_key: str, request: Request, db: Session = Depends(get_db)):
    return await execute_virtualized_request(db, service_key, "", request)


@router.api_route(
    "/virtual/{service_key}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
)
async def virtual_proxy(
    service_key: str, path: str, request: Request, db: Session = Depends(get_db)
):
    return await execute_virtualized_request(db, service_key, path, request)
