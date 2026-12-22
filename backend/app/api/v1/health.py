"""Health and system status endpoints for API v1."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.schemas.system import ApiHealthResponse, SystemStatusResponse
from app.services.system_status import build_system_status

router = APIRouter(tags=["system"])


@router.get("/health", response_model=ApiHealthResponse)
def api_health(settings: Settings = Depends(get_settings)) -> ApiHealthResponse:
    """API-scoped liveness check."""
    return ApiHealthResponse(
        status="ok",
        api_version="v1",
        execution_mode=settings.execution_mode,
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health/ready", response_model=SystemStatusResponse)
def readiness_check(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> SystemStatusResponse:
    """Production readiness check distinguishing storage/DB/config from optional LLM availability."""
    report = build_system_status(settings)
    is_ready = report.integrations.storage.operational and report.configuration.valid
    if settings.app_env == "production":
        is_ready = is_ready and report.integrations.database.operational
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report


@router.get("/system/status", response_model=SystemStatusResponse)
def system_status(settings: Settings = Depends(get_settings)) -> SystemStatusResponse:
    """Return structured readiness across configuration and integrations."""
    return build_system_status(settings)
