"""Phase 3A tests: Knowledge graph models, migration 0002, idempotent sync, and isolation."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.repositories.knowledge_graph_repo import KnowledgeGraphRepository


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "phase3a.db"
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
    return TestClient(app), factory


def test_alembic_0002_upgrade_and_downgrade_preserves_phase2(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_3a.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert "kg_nodes" in tables
    assert "kg_edges" in tables
    assert "research_sessions" in tables
    engine.dispose()

    command.downgrade(alembic_cfg, "0001_initial_phase2")
    engine2 = build_engine(db_url)
    tables_after = set(inspect(engine2).get_table_names())
    assert "kg_nodes" not in tables_after
    assert "kg_edges" not in tables_after
    assert "research_sessions" in tables_after
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_idempotent_sync_update_archive_and_filters(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Urban Air Pollution Graph",
            "original_task": "Analyze urban air pollution mitigation strategies.",
            "execution_mode": "demo",
        },
    ).json()
    sid = sess["id"]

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
    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "study.txt",
                b"Outer suburbs showed minimal PM2.5 reduction.",
                "text/plain",
            )
        },
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    )

    # First explicit sync (Phase 3F may have already synced on execution completion)
    sync1 = client.post(f"/api/v1/research-sessions/{sid}/knowledge-graph/sync")
    assert sync1.status_code == 200
    s1 = sync1.json()
    total_nodes_1 = s1["nodes_created"] + s1["nodes_unchanged"]
    total_edges_1 = s1["edges_created"] + s1["edges_unchanged"]
    assert total_nodes_1 >= 6
    assert total_edges_1 >= 5

    # Second sync is strictly idempotent
    sync2 = client.post(f"/api/v1/research-sessions/{sid}/knowledge-graph/sync")
    assert sync2.status_code == 200
    s2 = sync2.json()
    assert s2["nodes_created"] == 0
    assert s2["edges_created"] == 0
    assert s2["nodes_unchanged"] == total_nodes_1
    assert s2["edges_unchanged"] == total_edges_1

    # Update session title + archive -> sync reflects update and archived_at
    client.patch(
        f"/api/v1/research-sessions/{sid}",
        json={"title": "Urban Air Pollution Graph v2"},
    )
    client.post(f"/api/v1/research-sessions/{sid}/archive")
    sync3 = client.post(f"/api/v1/research-sessions/{sid}/knowledge-graph/sync").json()
    assert sync3["nodes_updated"] >= 1

    # Query graph with filters
    graph_all = client.get(f"/api/v1/research-sessions/{sid}/knowledge-graph").json()
    assert graph_all["node_count"] >= 6
    assert graph_all["edge_count"] >= 5

    sess_only = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph?node_type=research_session"
    ).json()
    assert sess_only["node_count"] == 1
    assert sess_only["nodes"][0]["label"] == "Urban Air Pollution Graph v2"
    assert sess_only["nodes"][0]["archived_at"] is not None

    search_res = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph?q=brief.txt"
    ).json()
    assert search_res["node_count"] == 2

    source_search = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph?node_type=source&q=brief.txt"
    ).json()
    assert source_search["node_count"] == 1


def test_graph_integrity_validation_and_workspace_isolation(tmp_path: Path) -> None:
    client, factory = _make_client(tmp_path)
    ws_a = {"X-Test-Workspace-Id": "ws-a"}
    ws_b = {"X-Test-Workspace-Id": "ws-b"}

    sid_a = client.post(
        "/api/v1/research-sessions",
        headers=ws_a,
        json={
            "title": "Workspace A Graph",
            "original_task": "Private workspace A task.",
        },
    ).json()["id"]
    client.post(f"/api/v1/research-sessions/{sid_a}/knowledge-graph/sync", headers=ws_a)

    # Workspace B cannot view or sync Workspace A's graph
    assert (
        client.get(
            f"/api/v1/research-sessions/{sid_a}/knowledge-graph", headers=ws_b
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/research-sessions/{sid_a}/knowledge-graph/sync", headers=ws_b
        ).status_code
        == 404
    )

    # Repository-level integrity checks
    db = factory()
    try:
        repo = KnowledgeGraphRepository(db)
        n_a, _ = repo.upsert_node(
            workspace_id="ws-a",
            research_session_id=sid_a,
            node_type="topic",
            entity_key="ws-a:topic:t1",
            label="Air Quality",
        )
        n_b, _ = repo.upsert_node(
            workspace_id="ws-b",
            research_session_id=None,
            node_type="topic",
            entity_key="ws-b:topic:t2",
            label="Other Workspace Topic",
        )

        # Cross-workspace edge rejected
        with pytest.raises(ValueError):
            repo.upsert_edge(
                workspace_id="ws-a",
                research_session_id=sid_a,
                source_node_id=n_a.id,
                target_node_id=n_b.id,
                relationship_type="RELATES_TO",
            )

        # Self-referential edge rejected
        with pytest.raises(ValueError):
            repo.upsert_edge(
                workspace_id="ws-a",
                research_session_id=sid_a,
                source_node_id=n_a.id,
                target_node_id=n_a.id,
                relationship_type="RELATES_TO",
            )

        # Invalid relationship type rejected
        with pytest.raises(ValueError):
            repo.upsert_edge(
                workspace_id="ws-a",
                research_session_id=sid_a,
                source_node_id=n_a.id,
                target_node_id="missing",
                relationship_type="INVALID_REL",
            )

        # Invalid confidence rejected
        with pytest.raises(ValueError):
            repo.upsert_edge(
                workspace_id="ws-a",
                research_session_id=sid_a,
                source_node_id=n_a.id,
                target_node_id="missing",
                relationship_type="SUPPORTS",
                confidence=1.5,
            )
    finally:
        db.close()
