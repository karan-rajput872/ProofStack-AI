"""PostgreSQL-compatible database configuration, session factory, and health probe."""

from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


@dataclass(frozen=True)
class DatabaseStatus:
    configured: bool
    reachable: bool
    operational: bool
    engine: str
    detail: str


def build_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine for PostgreSQL or local SQLite."""
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite and ":///" in database_url and ":memory:" not in database_url:
        db_path = database_url.split(":///", 1)[1]
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    connect_args = {"check_same_thread": False} if is_sqlite else {"connect_timeout": 5}
    engine_kwargs: dict = {
        "pool_pre_ping": True,
        "connect_args": connect_args,
    }
    if not is_sqlite:
        engine_kwargs.update(
            {
                "pool_size": 5,
                "max_overflow": 10,
                "pool_recycle": 300,
            }
        )
    engine = create_engine(database_url, **engine_kwargs)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


_engine_cache: dict[str, tuple[Engine, sessionmaker[Session]]] = {}


def get_session_factory(settings: Settings) -> sessionmaker[Session]:
    """Return a cached sessionmaker for the effective database URL."""
    url = settings.effective_database_url
    if url not in _engine_cache:
        engine = build_engine(url)
        if url.startswith("sqlite"):
            Base.metadata.create_all(bind=engine)
        factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        _engine_cache[url] = (engine, factory)
    return _engine_cache[url][1]


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional SQLAlchemy session."""
    settings = get_settings()
    factory = get_session_factory(settings)
    db = factory()
    try:
        yield db
    finally:
        db.close()


def dispose_all_engines() -> None:
    """Dispose all cached SQLAlchemy engines cleanly on application shutdown."""
    for engine, _ in _engine_cache.values():
        engine.dispose()
    _engine_cache.clear()


def check_database_status(database_url: str | None) -> DatabaseStatus:
    """Probe PostgreSQL configuration and live reachability without crashing startup."""
    if not database_url or not database_url.strip():
        return DatabaseStatus(
            configured=False,
            reachable=False,
            operational=False,
            engine="postgresql",
            detail="DATABASE_URL not configured; using local SQLite development store.",
        )

    parsed = urlparse(database_url)
    if not parsed.scheme.startswith("postgresql"):
        return DatabaseStatus(
            configured=True,
            reachable=False,
            operational=False,
            engine=parsed.scheme or "unknown",
            detail="DATABASE_URL is configured but does not use a PostgreSQL-compatible scheme.",
        )

    try:
        engine = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 2},
        )
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return DatabaseStatus(
            configured=True,
            reachable=True,
            operational=True,
            engine="postgresql",
            detail="PostgreSQL connection verified.",
        )
    except Exception:
        return DatabaseStatus(
            configured=True,
            reachable=False,
            operational=False,
            engine="postgresql",
            detail="DATABASE_URL configured, but PostgreSQL server is not reachable.",
        )
