"""Phase 2A tests: Alembic migrations, ResearchSession CRUD, isolation, and FK constraints."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.models.research import ResearchSource
from sqlalchemy.orm import sessionmaker


def _make_test_client(tmp_path: Path, *, app_env: str = "test") -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "phase2a_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(app_env=app_env, dev_database_url=db_url)  # type: ignore[arg-type]
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app), session_factory


def test_alembic_upgrade_and_downgrade_cycle(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_cycle.db"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")


def test_research_session_crud_and_archive(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path)

    create_resp = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Urban Air Pollution Study",
            "original_task": "Analyze urban air pollution and city-level mitigation strategies.",
            "execution_mode": "demo",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    session_id = created["id"]
    assert created["status"] == "draft"
    assert created["workspace_id"] == "dev-workspace"

    get_resp = client.get(f"/api/v1/research-sessions/{session_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["title"] == "Urban Air Pollution Study"

    list_resp = client.get("/api/v1/research-sessions?limit=10&offset=0")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] == 1

    patch_resp = client.patch(
        f"/api/v1/research-sessions/{session_id}",
        json={"title": "Urban Air Pollution Study v2", "status": "queued"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "queued"

    # Invalid transition: queued -> completed directly is forbidden
    invalid_resp = client.patch(
        f"/api/v1/research-sessions/{session_id}",
        json={"status": "completed"},
    )
    assert invalid_resp.status_code == 409

    archive_resp = client.post(f"/api/v1/research-sessions/{session_id}/archive")
    assert archive_resp.status_code == 200
    assert archive_resp.json()["status"] == "archived"

    # Archived sessions are excluded by default
    list_after = client.get("/api/v1/research-sessions")
    assert list_after.json()["total"] == 0


def test_session_workspace_isolation_and_production_auth_guard(tmp_path: Path) -> None:
    client, _ = _make_test_client(tmp_path)

    resp_a = client.post(
        "/api/v1/research-sessions",
        headers={"X-Test-Workspace-Id": "workspace-a"},
        json={
            "title": "Workspace A Session",
            "original_task": "Private research task for workspace A.",
        },
    )
    assert resp_a.status_code == 201
    session_a_id = resp_a.json()["id"]

    # Workspace B cannot see or mutate Workspace A's session
    get_b = client.get(
        f"/api/v1/research-sessions/{session_a_id}",
        headers={"X-Test-Workspace-Id": "workspace-b"},
    )
    assert get_b.status_code == 404

    list_b = client.get(
        "/api/v1/research-sessions",
        headers={"X-Test-Workspace-Id": "workspace-b"},
    )
    assert list_b.status_code == 200
    assert list_b.json()["total"] == 0

    # Production mode rejects unauthenticated requests
    prod_client, _ = _make_test_client(tmp_path, app_env="production")
    prod_resp = prod_client.get(
        "/api/v1/research-sessions",
        headers={"X-Test-Workspace-Id": "workspace-a"},
    )
    assert prod_resp.status_code == 401


def test_foreign_key_constraint_enforced_for_sources(tmp_path: Path) -> None:
    _, session_factory = _make_test_client(tmp_path)
    db = session_factory()
    try:
        orphan_source = ResearchSource(
            session_id="non-existent-session-id",
            original_filename="test.txt",
            normalized_filename="test.txt",
            mime_type="text/plain",
            file_size_bytes=12,
            sha256_checksum="a" * 64,
            storage_reference="uploads/test.txt",
        )
        db.add(orphan_source)
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()
