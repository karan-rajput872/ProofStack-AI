"""Phase 5.1C Database-backed sliding-window rate limiter."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.platform import RateLimitEvent


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enforce_rate_limit(
    db: Session,
    settings: Settings,
    *,
    rate_key: str,
    category: str,
    max_requests: int,
) -> None:
    """Enforce a persistent DB-backed sliding-window rate limit."""
    if not settings.rate_limit_enabled:
        return

    now = _utcnow()
    window_start = now - timedelta(seconds=settings.rate_limit_window_seconds)
    current_count = int(
        db.scalar(
            select(func.count(RateLimitEvent.id)).where(
                RateLimitEvent.rate_key == rate_key,
                RateLimitEvent.category == category,
                RateLimitEvent.created_at >= window_start,
            )
        )
        or 0
    )
    if current_count >= max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Rate limit exceeded for '{category}'. Please retry later.",
            headers={"Retry-After": str(settings.rate_limit_window_seconds)},
        )

    db.add(RateLimitEvent(rate_key=rate_key, category=category, created_at=now))
    db.commit()
