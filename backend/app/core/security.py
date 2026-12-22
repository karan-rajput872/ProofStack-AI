"""Authentication principal boundary and workspace isolation."""

from dataclasses import dataclass

from fastapi import Cookie, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db


@dataclass(frozen=True)
class Principal:
    """Authenticated workspace principal."""

    workspace_id: str
    auth_method: str
    user_id: str | None = None
    is_guest: bool = False


def get_current_principal(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None, alias="Authorization"),
    session_cookie: str | None = Cookie(default=None, alias="proofstack_session"),
    x_test_workspace_id: str | None = Header(default=None, alias="X-Test-Workspace-Id"),
) -> Principal:
    """Resolve and verify the current workspace principal.

    - If a Bearer token or HttpOnly `proofstack_session` cookie is provided, it is
      cryptographically verified and checked against `auth_sessions` in every mode.
    - In `production`, valid verified credentials are strictly required (HTTP 401 otherwise).
    - In `test`, `X-Test-Workspace-Id` is honored when no Bearer/cookie token is supplied.
    - In `development`, falls back to `DEV_WORKSPACE_ID` when unauthenticated.
    """
    raw_token: str | None = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif session_cookie:
        raw_token = session_cookie.strip()

    if raw_token:
        from app.services.auth_service import AuthService

        user, _ = AuthService(db, settings).verify_access_token(raw_token)
        return Principal(
            workspace_id=user.workspace_id,
            auth_method="jwt_guest" if user.is_guest else "jwt_user",
            user_id=user.id,
            is_guest=user.is_guest,
        )

    if settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required in production mode.",
        )

    if settings.app_env == "test" and x_test_workspace_id:
        cleaned = x_test_workspace_id.strip()
        if cleaned:
            return Principal(workspace_id=cleaned, auth_method="test_header")

    return Principal(
        workspace_id=settings.dev_workspace_id,
        auth_method="dev_default",
    )
