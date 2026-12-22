"""Phase 4E REST API routes for report generation, listing, and authorized export downloads."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.schemas.reproducibility import ReportGenerateRequest, ResearchReportResponse
from app.services.report_generation_service import ReportGenerationService

router = APIRouter(tags=["reports"])


@router.post(
    "/research-runs/{run_id}/reports",
    response_model=ResearchReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_run_report(
    run_id: str,
    payload: ReportGenerateRequest,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchReportResponse:
    return ReportGenerationService(db, settings).generate_report(
        principal.workspace_id, run_id, payload
    )


@router.get(
    "/research-runs/{run_id}/reports",
    response_model=list[ResearchReportResponse],
)
def list_run_reports(
    run_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchReportResponse]:
    return ReportGenerationService(db, settings).list_reports_for_run(
        principal.workspace_id, run_id
    )


@router.get(
    "/research-sessions/{session_id}/reports",
    response_model=list[ResearchReportResponse],
)
def list_session_reports(
    session_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[ResearchReportResponse]:
    return ReportGenerationService(db, settings).list_reports_for_session(
        principal.workspace_id, session_id
    )


@router.get("/reports/{report_id}", response_model=ResearchReportResponse)
def get_report(
    report_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResearchReportResponse:
    return ReportGenerationService(db, settings).get_report(
        principal.workspace_id, report_id
    )


@router.get("/reports/{report_id}/download")
def download_report(
    report_id: str,
    principal: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    report, raw, media_type = ReportGenerationService(db, settings).get_report_download(
        principal.workspace_id, report_id
    )
    return Response(
        content=raw,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{report.filename}"',
            "X-Content-SHA256": report.content_hash or "",
        },
    )
