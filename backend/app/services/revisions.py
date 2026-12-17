"""Transactional scenario versions and per-session state."""

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.entities import AuditEvent, Cursor, Revision, Scenario
from app.schemas.api import ScenarioBase, ScenarioRead
from app.services.contracts import inspect_contract


def current(db: Session, scenario_id: int, version: int | None = None) -> Revision:
    query = select(Revision).where(Revision.scenario_id == scenario_id)
    if version is not None:
        query = query.where(Revision.version == version)
    record = db.scalar(query.order_by(Revision.version.desc()).limit(1))
    if record is None:
        raise HTTPException(404, "Scenario version not found")
    return record


def view(scenario: Scenario, row: Revision) -> ScenarioRead:
    return ScenarioRead(
        **row.definition,
        version=row.version,
        id=scenario.id,
        service_id=scenario.service_id,
        created_at=scenario.created_at,
        updated_at=row.created_at,
    )


def snapshot(db: Session, scenario: Scenario, definition: ScenarioBase, version: int) -> Revision:
    row = Revision(
        scenario_id=scenario.id, version=version, definition=definition.model_dump(mode="json")
    )
    db.add(row)
    return row


def save(
    db: Session,
    scenario: Scenario,
    definition: ScenarioBase,
    *,
    previous: int,
    restored_from: int | None = None,
) -> ScenarioRead:
    report = inspect_contract(scenario.service.key, definition)
    if report["errors"]:
        raise HTTPException(422, " · ".join(report["errors"]))
    for field, value in definition.model_dump().items():
        if field in Scenario.__table__.columns:
            setattr(scenario, field, value)
    try:
        db.flush()
        row = snapshot(db, scenario, definition, previous + 1)
        db.add(
            AuditEvent(
                service_key=scenario.service.key,
                action="RESTORE" if restored_from else "SAVE",
                details={
                    "scenario": definition.key,
                    "version": row.version,
                    "restored_from": restored_from,
                },
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Scenario changed concurrently. Refresh before saving.") from exc
    return view(scenario, row)


def next_position(db: Session, row: Revision, session: str, length: int) -> int:
    if length == 1:
        return 0
    # The unique key and atomic update serialize only callers sharing this cursor.
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else pg_insert
    stmt = insert(Cursor).values(
        scenario_id=row.scenario_id, version=row.version, session=session, position=0
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["scenario_id", "version", "session"],
        set_={"position": Cursor.position + 1},
    ).returning(Cursor.position)
    return min(db.scalar(stmt), length - 1)


def clear_positions(db: Session, scenario_id: int, session: str | None = None):
    stmt = delete(Cursor).where(Cursor.scenario_id == scenario_id)
    if session is not None:
        stmt = stmt.where(Cursor.session == session)
    db.execute(stmt)
