"""Phase 3F tests: Execution-to-Knowledge-Graph integration and non-blocking failure isolation."""

from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.services.knowledge_graph_sync_service import KnowledgeGraphSyncService


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase3f.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        app_env="test",
        dev_database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        irys_blackboard_dir=str(tmp_path / "blackboards"),
    )
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_execution_auto_syncs_intelligence_and_blackboard(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Phase 3F Auto Integration",
            "original_task": "Analyze urban air pollution and Low Emission Zone mitigation.",
        },
    ).json()["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "brief.txt",
                b"Low Emission Zones reduced inner-city NO2 effectively.",
                "text/plain",
            )
        },
    )
    exe = client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    ).json()
    assert exe["status"] == "completed"

    events = client.get(f"/api/v1/executions/{exe['id']}/events").json()
    assert any(e["event_type"] == "intelligence_synced" for e in events)

    kg = client.get(f"/api/v1/research-sessions/{sid}/knowledge-graph").json()
    assert kg["node_count"] >= 4

    bb = client.get(f"/api/v1/research-sessions/{sid}/blackboard").json()
    assert any("Knowledge Graph" in (e.get("label") or "") for e in bb["entries"])


def test_graph_sync_failure_does_not_fail_completed_execution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Non-blocking Sync Failure",
            "original_task": "Verify execution stays completed if graph sync fails.",
        },
    ).json()["id"]

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated graph sync failure")

    monkeypatch.setattr(KnowledgeGraphSyncService, "sync_session", _boom)

    exe = client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    ).json()
    assert exe["status"] == "completed"

    events = client.get(f"/api/v1/executions/{exe['id']}/events").json()
    assert any(e["event_type"] == "intelligence_sync_warning" for e in events)
