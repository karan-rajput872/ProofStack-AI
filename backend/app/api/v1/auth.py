"""Phase 5.1A & 5.1B Authentication and isolated Guest Workspace REST API routes."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import Principal, get_current_principal
from app.services.auth_service import AuthService
from app.services.rate_limit_service import enforce_rate_limit

router = APIRouter(prefix="/auth", tags=["auth"])


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    workspace_id: str
    display_name: str
    is_guest: bool
    expires_at: datetime


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)


class PrincipalInfoResponse(BaseModel):
    workspace_id: str
    auth_method: str
    user_id: str | None = None
    is_guest: bool = False


def _set_session_cookie(response: Response, token: str, settings: Settings, ttl_minutes: int) -> None:
    is_prod = settings.app_env == "production"
    response.set_cookie(
        key="proofstack_session",
        value=token,
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
        max_age=ttl_minutes * 60,
        path="/",
    )


@router.post("/guest", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def create_guest(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        db,
        settings,
        rate_key=f"ip:{client_ip}",
        category="guest_create",
        max_requests=settings.rate_limit_guest_per_window,
    )
    data = AuthService(db, settings).create_guest_session()
    _set_session_cookie(response, data["access_token"], settings, settings.guest_session_ttl_minutes)
    return AuthTokenResponse(**data)


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_account(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        db,
        settings,
        rate_key=f"ip:{client_ip}",
        category="auth_register",
        max_requests=settings.rate_limit_auth_per_window,
    )
    data = AuthService(db, settings).register_user(
        payload.email, payload.password, payload.display_name
    )
    _set_session_cookie(response, data["access_token"], settings, settings.auth_token_ttl_minutes)
    return AuthTokenResponse(**data)


@router.post("/login", response_model=AuthTokenResponse)
def login_account(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(
        db,
        settings,
        rate_key=f"ip:{client_ip}",
        category="auth_login",
        max_requests=settings.rate_limit_auth_per_window,
    )
    data = AuthService(db, settings).login_user(payload.email, payload.password)
    _set_session_cookie(response, data["access_token"], settings, settings.auth_token_ttl_minutes)
    return AuthTokenResponse(**data)


@router.post("/logout")
def logout_account(
    response: Response,
    authorization: str | None = Header(default=None, alias="Authorization"),
    session_cookie: str | None = Cookie(default=None, alias="proofstack_session"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif session_cookie:
        raw_token = session_cookie.strip()
    if raw_token:
        AuthService(db, settings).revoke_token(raw_token)
    is_prod = settings.app_env == "production"
    response.delete_cookie(
        "proofstack_session",
        path="/",
        httponly=True,
        secure=is_prod,
        samesite="none" if is_prod else "lax",
    )
    return {"status": "logged_out"}


@router.get("/me", response_model=PrincipalInfoResponse)
def get_current_identity(
    principal: Principal = Depends(get_current_principal),
) -> PrincipalInfoResponse:
    return PrincipalInfoResponse(
        workspace_id=principal.workspace_id,
        auth_method=principal.auth_method,
        user_id=principal.user_id,
        is_guest=principal.is_guest,
    )
