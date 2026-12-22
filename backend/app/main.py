"""FastAPI application factory and entry point."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from urllib.parse import urlparse
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.database import dispose_all_engines
from app.core.logging import configure_logging
from app.schemas.system import ErrorDetail, ErrorResponse, HealthResponse


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the ProofStack AI FastAPI application."""
    cfg = settings or get_settings()
    logger = configure_logging(cfg.log_level)

    valid, issues = cfg.validate_runtime()
    if not valid:
        for issue in issues:
            logger.warning("Configuration warning: %s", issue)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        logger.info("ProofStack AI backend starting (mode=%s).", cfg.execution_mode)
        try:
            yield
        finally:
            dispose_all_engines()
            logger.info("ProofStack AI backend shutdown complete.")

    app = FastAPI(
        title="ProofStack AI API",
        version=cfg.app_version,
        description="Evidence-first autonomous research workspace backend.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Test-Workspace-Id", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context_and_csrf_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        # CSRF Origin guard for cookie-authenticated state-changing requests
        if (
            request.method in ("POST", "PUT", "PATCH", "DELETE")
            and "proofstack_session" in request.cookies
            and not request.headers.get("Authorization")
        ):
            origin = request.headers.get("Origin")
            if origin and origin not in cfg.cors_origins_list:
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "csrf_origin_rejected",
                            "message": "Cross-site request origin is not in CORS_ALLOWED_ORIGINS.",
                        }
                    },
                    headers={"X-Request-ID": request_id},
                )
            if not origin:
                referer = request.headers.get("Referer")
                if referer:
                    ref_parsed = urlparse(referer)
                    ref_origin = f"{ref_parsed.scheme}://{ref_parsed.netloc}"
                    if ref_origin not in cfg.cors_origins_list:
                        return JSONResponse(
                            status_code=403,
                            content={
                                "error": {
                                    "code": "csrf_origin_rejected",
                                    "message": "Cross-site referer origin is not in CORS_ALLOWED_ORIGINS.",
                                }
                            },
                            headers={"X-Request-ID": request_id},
                        )

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        payload = ErrorResponse(
            error=ErrorDetail(
                code=f"http_{exc.status_code}",
                message=str(exc.detail),
            )
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=payload.model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        payload = ErrorResponse(
            error=ErrorDetail(
                code="validation_error",
                message="Request validation failed.",
                details=[
                    {"loc": list(err.get("loc", ())), "msg": err.get("msg", "")}
                    for err in exc.errors()
                ],
            )
        )
        return JSONResponse(status_code=422, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server exception: %s", type(exc).__name__)
        payload = ErrorResponse(
            error=ErrorDetail(
                code="internal_error",
                message="An unexpected internal error occurred.",
            )
        )
        return JSONResponse(status_code=500, content=payload.model_dump())

    @app.get("/health", response_model=HealthResponse, tags=["health"])
    def root_health() -> HealthResponse:
        """Basic service liveness endpoint."""
        return HealthResponse(
            status="ok",
            service=cfg.app_name,
            version=cfg.app_version,
            timestamp=datetime.now(timezone.utc),
        )

    app.include_router(api_v1_router)
    return app


app = create_app()
