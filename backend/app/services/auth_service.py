"""Phase 5.1A & 5.1B Authentication, JWT verification, and isolated Guest Workspace service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Any
import uuid

from fastapi import HTTPException, status
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, is_real_secret
from app.models.platform import AuthSession, UserAccount

_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _signing_secret(settings: Settings) -> str:
    if is_real_secret(settings.auth_secret_key):
        return (settings.auth_secret_key or "").strip()
    if settings.app_env == "production":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Production authentication secret is not configured.",
        )
    return _EPHEMERAL_DEV_SECRET


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return f"scrypt${salt}${derived.hex()}"


def verify_password(password: str, stored_hash: str | None) -> bool:
    if not stored_hash or not stored_hash.startswith("scrypt$"):
        return False
    parts = stored_hash.split("$", 2)
    if len(parts) != 3:
        return False
    _, salt, expected_hex = parts
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt.encode("utf-8"),
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return hmac.compare_digest(derived.hex(), expected_hex)


class AuthService:
    """Issues, verifies, and revokes server-signed HS256 JWTs and guest workspaces."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def _issue_session_token(
        self, user: UserAccount, *, ttl_minutes: int
    ) -> tuple[str, AuthSession]:
        now = _utcnow()
        expires = now + timedelta(minutes=ttl_minutes)
        jti = str(uuid.uuid4())
        session_row = AuthSession(
            id=jti,
            user_id=user.id,
            workspace_id=user.workspace_id,
            is_guest=user.is_guest,
            expires_at=expires,
        )
        self._db.add(session_row)
        self._db.commit()
        self._db.refresh(session_row)

        payload: dict[str, Any] = {
            "sub": user.id,
            "jti": jti,
            "workspace_id": user.workspace_id,
            "is_guest": user.is_guest,
            "iss": self._settings.auth_issuer,
            "aud": self._settings.auth_audience,
            "iat": int(now.timestamp()),
            "nbf": int(now.timestamp()),
            "exp": int(expires.timestamp()),
        }
        token = jwt.encode(payload, _signing_secret(self._settings), algorithm="HS256")
        return token, session_row

    def create_guest_session(self) -> dict[str, Any]:
        guest_id = str(uuid.uuid4())
        workspace_id = f"guest-{guest_id[:12]}"
        user = UserAccount(
            id=guest_id,
            email=None,
            display_name=f"Guest {guest_id[:6]}",
            password_hash=None,
            is_guest=True,
            workspace_id=workspace_id,
        )
        self._db.add(user)
        self._db.commit()
        self._db.refresh(user)
        token, sess = self._issue_session_token(
            user, ttl_minutes=self._settings.guest_session_ttl_minutes
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "workspace_id": user.workspace_id,
            "display_name": user.display_name,
            "is_guest": True,
            "expires_at": sess.expires_at,
        }

    def register_user(
        self, email: str, password: str, display_name: str | None = None
    ) -> dict[str, Any]:
        norm_email = email.strip().lower()
        existing = self._db.scalar(
            select(UserAccount).where(UserAccount.email == norm_email)
        )
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
        uid = str(uuid.uuid4())
        user = UserAccount(
            id=uid,
            email=norm_email,
            display_name=(display_name or norm_email.split("@")[0])[:120],
            password_hash=hash_password(password),
            is_guest=False,
            workspace_id=f"ws-{uid[:12]}",
        )
        self._db.add(user)
        self._db.commit()
        self._db.refresh(user)
        token, sess = self._issue_session_token(
            user, ttl_minutes=self._settings.auth_token_ttl_minutes
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "workspace_id": user.workspace_id,
            "display_name": user.display_name,
            "is_guest": False,
            "expires_at": sess.expires_at,
        }

    def login_user(self, email: str, password: str) -> dict[str, Any]:
        norm_email = email.strip().lower()
        user = self._db.scalar(
            select(UserAccount).where(UserAccount.email == norm_email)
        )
        if user is None or not verify_password(password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )
        token, sess = self._issue_session_token(
            user, ttl_minutes=self._settings.auth_token_ttl_minutes
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user_id": user.id,
            "workspace_id": user.workspace_id,
            "display_name": user.display_name,
            "is_guest": user.is_guest,
            "expires_at": sess.expires_at,
        }

    def verify_access_token(self, token: str) -> tuple[UserAccount, AuthSession]:
        try:
            claims = jwt.decode(
                token,
                _signing_secret(self._settings),
                algorithms=["HS256"],
                issuer=self._settings.auth_issuer,
                audience=self._settings.auth_audience,
                options={"require": ["sub", "jti", "workspace_id", "exp", "iss", "aud"]},
            )
        except jwt.PyJWTError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Invalid or expired authentication token: {type(exc).__name__}",
            ) from exc

        jti = str(claims["jti"])
        sub = str(claims["sub"])
        sess = self._db.get(AuthSession, jti)
        if sess is None or sess.revoked_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication session has been revoked or does not exist.",
            )
        if _ensure_utc(sess.expires_at) <= _utcnow():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication session has expired.",
            )
        user = self._db.get(UserAccount, sub)
        if user is None or user.workspace_id != claims.get("workspace_id"):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid workspace identity.",
            )
        return user, sess

    def revoke_token(self, token: str) -> None:
        _, sess = self.verify_access_token(token)
        sess.revoked_at = _utcnow()
        self._db.commit()
