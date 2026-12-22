"""Pydantic schemas for health, system status, and standardized errors."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    timestamp: datetime


class ApiHealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    api_version: str = "v1"
    execution_mode: Literal["demo", "live"]
    timestamp: datetime


class ServiceInfo(BaseModel):
    name: str
    version: str
    status: Literal["running"] = "running"
    execution_mode: Literal["demo", "live"]


class ConfigurationStatus(BaseModel):
    valid: bool
    issues: list[str] = Field(default_factory=list)


class DatabaseIntegrationStatus(BaseModel):
    configured: bool
    reachable: bool
    operational: bool
    engine: str
    detail: str


class IrysIntegrationStatus(BaseModel):
    configured: bool
    reachable: bool
    operational: bool
    mode: str
    detail: str


class LlmIntegrationStatus(BaseModel):
    configured: bool
    reachable: bool
    operational: bool
    provider: str
    detail: str


class StorageIntegrationStatus(BaseModel):
    configured: bool
    operational: bool
    backend: str
    detail: str


class IntegrationsReport(BaseModel):
    database: DatabaseIntegrationStatus
    irys: IrysIntegrationStatus
    llm_provider: LlmIntegrationStatus
    storage: StorageIntegrationStatus


class SystemStatusResponse(BaseModel):
    service: ServiceInfo
    configuration: ConfigurationStatus
    integrations: IntegrationsReport
    timestamp: datetime


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: list[Any] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorDetail
