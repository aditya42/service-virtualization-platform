from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.entities import FaultType, ServiceMode


class ScenarioBase(BaseModel):
    key: str
    name: str
    description: str = ""
    match_method: str = "*"
    match_path: str = "*"
    status_code: int = Field(default=200, ge=100, le=599)
    delay_ms: int = Field(default=0, ge=0, le=120000)
    response_headers: dict[str, str] = Field(default_factory=dict)
    response_body: Any = Field(default_factory=dict)
    fault_type: FaultType = FaultType.NONE


class ScenarioCreate(ScenarioBase):
    pass


class ScenarioUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    match_method: str | None = None
    match_path: str | None = None
    status_code: int | None = Field(default=None, ge=100, le=599)
    delay_ms: int | None = Field(default=None, ge=0, le=120000)
    response_headers: dict[str, str] | None = None
    response_body: Any | None = None
    fault_type: FaultType | None = None


class ScenarioRead(ScenarioBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_id: int
    created_at: datetime
    updated_at: datetime


class ServiceCreate(BaseModel):
    key: str
    name: str
    description: str = ""
    real_base_url: str | None = None
    mode: ServiceMode = ServiceMode.MOCK
    enabled: bool = True


class ServiceUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    real_base_url: str | None = None
    enabled: bool | None = None


class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    key: str
    name: str
    description: str
    real_base_url: str | None
    mode: ServiceMode
    enabled: bool
    active_scenario_id: int | None
    active_scenario: ScenarioRead | None = None
    scenario_count: int = 0


class ActivationRequest(BaseModel):
    mode: ServiceMode
    scenario_id: int | None = None


class AuditRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    service_key: str
    action: str
    details: dict[str, Any]
    created_at: datetime
