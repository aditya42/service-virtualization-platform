from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy import Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ServiceMode(str, Enum):
    REAL = "REAL"
    MOCK = "MOCK"
    FAULT = "FAULT"


class FaultType(str, Enum):
    NONE = "NONE"
    TIMEOUT = "TIMEOUT"
    CONNECTION_RESET = "CONNECTION_RESET"
    HTTP_ERROR = "HTTP_ERROR"


class ServiceDependency(Base):
    __tablename__ = "service_dependencies"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    real_base_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mode: Mapped[ServiceMode] = mapped_column(SqlEnum(ServiceMode), default=ServiceMode.MOCK)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    active_scenario_id: Mapped[int | None] = mapped_column(
        ForeignKey("scenarios.id", use_alter=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    scenarios: Mapped[list["Scenario"]] = relationship(
        "Scenario",
        back_populates="service",
        foreign_keys="Scenario.service_id",
        cascade="all, delete-orphan",
    )
    active_scenario: Mapped["Scenario | None"] = relationship(
        "Scenario",
        foreign_keys=[active_scenario_id],
        post_update=True,
    )


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("service_dependencies.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(96), index=True)
    name: Mapped[str] = mapped_column(String(128))
    description: Mapped[str] = mapped_column(Text, default="")
    match_method: Mapped[str] = mapped_column(String(16), default="*")
    match_path: Mapped[str] = mapped_column(String(512), default="*")
    status_code: Mapped[int] = mapped_column(Integer, default=200)
    delay_ms: Mapped[int] = mapped_column(Integer, default=0)
    response_headers: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    response_body: Mapped[Any] = mapped_column(JSON, default=dict)
    fault_type: Mapped[FaultType] = mapped_column(SqlEnum(FaultType), default=FaultType.NONE)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    service: Mapped[ServiceDependency] = relationship(
        "ServiceDependency",
        back_populates="scenarios",
        foreign_keys=[service_id],
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    service_key: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )


class Revision(Base):
    """Append-only snapshots also work with databases created before versioning."""

    __tablename__ = "scenario_revisions"

    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )


class Cursor(Base):
    __tablename__ = "scenario_cursors"

    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    session: Mapped[str] = mapped_column(String(64), primary_key=True)
    position: Mapped[int] = mapped_column(default=0)
