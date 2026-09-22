from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.db.session import get_db
from app.models.entities import AuditEvent, Scenario, ServiceDependency
from app.schemas.api import (
    ActivationRequest,
    AuditRead,
    ScenarioCreate,
    ScenarioRead,
    ScenarioUpdate,
    ServiceCreate,
    ServiceRead,
    ServiceUpdate,
)
from app.services.proxy import execute_virtualized_request

router = APIRouter()


def _service_read(db: Session, service: ServiceDependency) -> ServiceRead:
    count = db.scalar(select(func.count(Scenario.id)).where(Scenario.service_id == service.id)) or 0
    data = ServiceRead.model_validate(service)
    data.scenario_count = count
    return data


@router.get("/health")
def health():
    return {"status": "UP"}


@router.get("/services", response_model=list[ServiceRead])
def list_services(db: Session = Depends(get_db)):
    services = db.scalars(select(ServiceDependency).options(joinedload(ServiceDependency.active_scenario)).order_by(ServiceDependency.name)).all()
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
    return db.scalars(select(Scenario).where(Scenario.service_id == service_id).order_by(Scenario.name)).all()


@router.post("/services/{service_id}/scenarios", response_model=ScenarioRead, status_code=201)
def create_scenario(service_id: int, payload: ScenarioCreate, db: Session = Depends(get_db)):
    service = db.get(ServiceDependency, service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Service not found")
    scenario = Scenario(service_id=service_id, **payload.model_dump())
    db.add(scenario)
    db.flush()
    if service.active_scenario_id is None:
        service.active_scenario_id = scenario.id
    db.commit()
    db.refresh(scenario)
    return scenario


@router.patch("/scenarios/{scenario_id}", response_model=ScenarioRead)
def update_scenario(scenario_id: int, payload: ScenarioUpdate, db: Session = Depends(get_db)):
    scenario = db.get(Scenario, scenario_id)
    if not scenario:
        raise HTTPException(status_code=404, detail="Scenario not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(scenario, key, value)
    db.commit()
    db.refresh(scenario)
    return scenario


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
    db.add(AuditEvent(
        service_key=service.key,
        action="ACTIVATE",
        details={"mode": payload.mode.value, "scenario_id": service.active_scenario_id},
    ))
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
async def virtual_proxy(service_key: str, path: str, request: Request, db: Session = Depends(get_db)):
    return await execute_virtualized_request(db, service_key, path, request)
