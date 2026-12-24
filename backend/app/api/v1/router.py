"""API v1 router registration."""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.claim_intelligence import router as claim_intelligence_router
from app.api.v1.executions import router as executions_router
from app.api.v1.health import router as health_router
from app.api.v1.irys import router as irys_router
from app.api.v1.knowledge_graph import router as knowledge_graph_router
from app.api.v1.reports import router as reports_router
from app.api.v1.research_intelligence import router as research_intelligence_router
from app.api.v1.research_runs import router as research_runs_router
from app.api.v1.research_sessions import router as research_sessions_router
from app.api.v1.sources import router as sources_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(health_router)
api_v1_router.include_router(irys_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(research_sessions_router)
api_v1_router.include_router(executions_router)
api_v1_router.include_router(research_runs_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(sources_router)
api_v1_router.include_router(knowledge_graph_router)
api_v1_router.include_router(claim_intelligence_router)
api_v1_router.include_router(research_intelligence_router)
