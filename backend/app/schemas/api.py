from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
    model_validator,
)

from app.models.entities import FaultType, ServiceMode

KEY = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$"


class ResponseStep(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid", allow_inf_nan=False)
    status_code: int = Field(default=200, ge=200, le=599)
    delay_ms: int = Field(default=0, ge=0, le=120000)
    jitter_ms: int = Field(default=0, ge=0, le=120000)
    response_headers: dict[str, str] = Field(default_factory=dict)
    response_body: JsonValue = Field(default_factory=dict)
    fault_type: FaultType = FaultType.NONE

    @field_validator("response_headers", "match_headers", check_fields=False)
    @classmethod
    def safe_headers(cls, value):
        seen = set()
        for name, header in value.items():
            if not re.fullmatch(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+", name) or name.lower() in seen:
                raise ValueError("Invalid or duplicate header name")
            if re.search(r"[^\x20-\x7e]", header):
                raise ValueError("Use printable ASCII header values")
            seen.add(name.lower())
        return value

    @model_validator(mode="after")
    def valid_response(self):
        reserved = {
            "connection",
            "transfer-encoding",
            "content-length",
            "content-encoding",
            "x-svp-version",
            "x-svp-step",
        }
        if reserved.intersection(name.lower() for name in self.response_headers):
            raise ValueError("Transport and scenario metadata headers are reserved")
        if self.delay_ms + self.jitter_ms > 120000:
            raise ValueError("Combined delay and jitter must be at most 120000 ms")
        if self.fault_type == FaultType.HTTP_ERROR and self.status_code < 400:
            raise ValueError("HTTP_ERROR requires a 4xx or 5xx status")
        return self


class ScenarioBase(ResponseStep):
    key: str = Field(max_length=96)
    name: str = Field(min_length=1, max_length=128)
    description: str = ""
    match_method: str = "*"
    match_path: str = Field(default="*", max_length=512)
    match_headers: dict[str, str] = Field(default_factory=dict)
    match_query: dict[str, str] = Field(default_factory=dict)
    match_json: JsonValue = None
    sequence: list[ResponseStep] = Field(default_factory=list, max_length=19)
    contract: str | None = Field(default=None, pattern=KEY, max_length=96)

    @field_validator("match_method")
    @classmethod
    def known_method(cls, value):
        method = value.upper()
        if method not in {"*", "GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"}:
            raise ValueError("Unknown HTTP method")
        return method

    @field_validator("match_path")
    @classmethod
    def valid_path(cls, value):
        if value != "*" and not re.fullmatch(r"/[^?#\s]*", value):
            raise ValueError(
                "Use * or a path starting with / and configure query fields separately"
            )
        return value

    @property
    def steps(self) -> list[ResponseStep]:
        return [self, *self.sequence]


class ScenarioCreate(ScenarioBase):
    key: str = Field(pattern=KEY, max_length=96)


class ScenarioUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int | None = Field(default=None, ge=1)
    name: str | None = None
    description: str | None = None
    match_method: str | None = None
    match_path: str | None = None
    match_headers: dict[str, str] | None = None
    match_query: dict[str, str] | None = None
    match_json: JsonValue = None
    status_code: int | None = None
    delay_ms: int | None = None
    jitter_ms: int | None = None
    response_headers: dict[str, str] | None = None
    response_body: JsonValue = None
    fault_type: FaultType | None = None
    sequence: list[ResponseStep] | None = None
    contract: str | None = None


class ScenarioRead(ScenarioBase):
    id: int
    service_id: int
    version: int = 1
    created_at: datetime
    updated_at: datetime


class ServiceCreate(BaseModel):
    key: str = Field(pattern=KEY, max_length=64)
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
