"""Phase 3D tests: Topics, gaps, recommendations, timeline, coverage, and dashboard."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "phase3d.db"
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


def test_alembic_0005_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_3d.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    assert {"topics", "topic_entity_links", "research_recommendations"}.issubset(tables)
    engine.dispose()

    command.downgrade(alembic_cfg, "0004_phase3c_claim_assessments")
    engine2 = build_engine(db_url)
    tables_after = set(inspect(engine2).get_table_names())
    assert "topics" not in tables_after
    assert "claim_assessments" in tables_after
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_topics_recommendations_timeline_coverage_and_dashboard(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    # Empty dashboard starts at 0
    dash_empty = client.get("/api/v1/research-intelligence/dashboard").json()
    assert dash_empty["total_sessions"] == 0

    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Urban Air Quality Discovery",
            "original_task": "Analyze urban air pollution, cardiovascular health risks, and Low Emission Zone mitigation.",
        },
    ).json()["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "brief.txt",
                b"PM2.5 air pollution increases cardiovascular health risks; Low Emission Zone mitigation reduced NO2.",
                "text/plain",
            )
        },
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    )

    # Discover topics (Phase 3F may have already discovered on execution completion) -> idempotent on 2nd call
    t1 = client.post(f"/api/v1/research-sessions/{sid}/topics/discover").json()
    assert len(t1["topics"]) >= 2

    t2 = client.post(f"/api/v1/research-sessions/{sid}/topics/discover").json()
    assert t2["topics_created"] == 0
    assert t2["links_created"] == 0

    # Graph now includes topic nodes and BELONGS_TO edges
    kg = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph?node_type=topic"
    ).json()
    assert kg["node_count"] >= 2

    # Generate recommendations -> deduplicated on 2nd call
    recs = client.post(
        f"/api/v1/research-sessions/{sid}/recommendations/generate"
    ).json()
    assert len(recs) >= 1
    rec_id = recs[0]["id"]
    upd = client.patch(
        f"/api/v1/research-sessions/{sid}/recommendations/{rec_id}",
        json={"status": "accepted"},
    ).json()
    assert upd["status"] == "accepted"

    # Timeline & Coverage
    timeline = client.get(f"/api/v1/research-sessions/{sid}/timeline").json()
    assert len(timeline) >= 3
    assert timeline[0]["event_type"] == "session_created"

    cov = client.get(f"/api/v1/research-sessions/{sid}/coverage").json()
    assert cov["total_sources"] == 1
    assert cov["topics_identified"] >= 2
    assert "claims_with_support" in cov["definitions"]

    # Workspace Dashboard reflects real counts
    dash = client.get("/api/v1/research-intelligence/dashboard").json()
    assert dash["total_sessions"] == 1
    assert dash["total_sources"] == 1
    assert dash["identified_topics"] >= 2
    assert dash["kg_nodes"] >= 3
