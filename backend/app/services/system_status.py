"""System status aggregation service."""

from datetime import datetime, timezone

from app.core.config import Settings
from app.core.database import check_database_status
from app.integrations.irys_adapter import IrysAdapter
from app.schemas.system import (
    ConfigurationStatus,
    DatabaseIntegrationStatus,
    IntegrationsReport,
    IrysIntegrationStatus,
    LlmIntegrationStatus,
    ServiceInfo,
    StorageIntegrationStatus,
    SystemStatusResponse,
)
from app.services.storage_service import build_storage_backend


def build_system_status(settings: Settings) -> SystemStatusResponse:
    """Collect truthful readiness across configuration, DB, Irys, and LLM provider."""
    config_valid, config_issues = settings.validate_runtime()
    db_status = check_database_status(settings.database_url)
    irys_status = IrysAdapter(settings).get_status()

    llm_configured = settings.active_llm_key_configured()
    llm_detail = (
        f"Provider '{settings.llm_provider}' key configured; live probe deferred to Phase 2 execution."
        if llm_configured
        else "No LLM API key configured; deterministic demo mode active."
    )

    try:
        storage_backend = build_storage_backend(settings)
        storage_ok = storage_backend.health_check()
        storage_name = storage_backend.backend_name
        storage_detail = f"Storage backend '{storage_name}' ready."
    except Exception as exc:
        storage_ok = False
        storage_name = settings.storage_backend
        storage_detail = f"Storage backend unavailable: {type(exc).__name__}"

    return SystemStatusResponse(
        service=ServiceInfo(
            name=settings.app_name,
            version=settings.app_version,
            status="running",
            execution_mode=settings.execution_mode,
        ),
        configuration=ConfigurationStatus(
            valid=config_valid,
            issues=config_issues,
        ),
        integrations=IntegrationsReport(
            database=DatabaseIntegrationStatus(
                configured=db_status.configured,
                reachable=db_status.reachable,
                operational=db_status.operational,
                engine=db_status.engine,
                detail=db_status.detail,
            ),
            irys=IrysIntegrationStatus(
                configured=irys_status.configured,
                reachable=irys_status.reachable,
                operational=irys_status.operational,
                mode=irys_status.mode,
                detail=irys_status.detail,
            ),
            llm_provider=LlmIntegrationStatus(
                configured=llm_configured,
                reachable=False,
                operational=False,
                provider=settings.llm_provider,
                detail=llm_detail,
            ),
            storage=StorageIntegrationStatus(
                configured=True,
                operational=storage_ok,
                backend=storage_name,
                detail=storage_detail,
            ),
        ),
        timestamp=datetime.now(timezone.utc),
    )
