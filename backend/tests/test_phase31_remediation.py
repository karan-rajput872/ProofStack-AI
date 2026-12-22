"""Phase 3.1 Remediation & Qualification Tests."""

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase31.db"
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


def test_node_edge_neighbour_endpoints_and_isolation(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    ws_a = {"X-Test-Workspace-Id": "ws-a"}
    ws_b = {"X-Test-Workspace-Id": "ws-b"}

    sid = client.post(
        "/api/v1/research-sessions",
        headers=ws_a,
        json={
            "title": "Phase 3.1 Graph Detail",
            "original_task": "Analyze urban air pollution and Low Emission Zone mitigation.",
        },
    ).json()["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        headers=ws_a,
        files={
            "file": (
                "brief.txt",
                b"PM2.5 air pollution increases respiratory risk; Low Emission Zone reduced NO2.",
                "text/plain",
            )
        },
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        headers=ws_a,
        json={"execution_mode": "demo", "run_async": False},
    )

    kg = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph", headers=ws_a
    ).json()
    assert kg["node_count"] >= 4
    assert kg["edge_count"] >= 3

    node_id = kg["nodes"][0]["id"]
    edge_id = kg["edges"][0]["id"]

    n_resp = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/nodes/{node_id}",
        headers=ws_a,
    )
    assert n_resp.status_code == 200
    assert n_resp.json()["id"] == node_id

    nb_resp = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/nodes/{node_id}/neighbours",
        headers=ws_a,
    )
    assert nb_resp.status_code == 200
    assert nb_resp.json()["node_count"] >= 1

    e_resp = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/edges/{edge_id}",
        headers=ws_a,
    )
    assert e_resp.status_code == 200
    assert e_resp.json()["id"] == edge_id

    # Workspace B cannot access node, neighbours, or edge
    for url in (
        f"/api/v1/research-sessions/{sid}/knowledge-graph/nodes/{node_id}",
        f"/api/v1/research-sessions/{sid}/knowledge-graph/nodes/{node_id}/neighbours",
        f"/api/v1/research-sessions/{sid}/knowledge-graph/edges/{edge_id}",
    ):
        assert client.get(url, headers=ws_b).status_code == 404


def test_auto_claim_assessment_and_reject_sets_requires_review(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Auto Assessment Remediation",
            "original_task": "Verify automatic claim assessment after execution.",
        },
    ).json()["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("doc.txt", b"Bus electrification lowers NO2.", "text/plain")},
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        json={"execution_mode": "demo", "run_async": False},
    )

    claims = client.get(f"/api/v1/research-sessions/{sid}/claims").json()
    assert len(claims) >= 1
    cid = claims[0]["id"]

    # Phase 3F auto-assessed v1 during post-execution sync
    intel = client.get(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/intelligence"
    ).json()
    assert intel["assessment_count"] == 1
    assert intel["latest_assessment"]["assessment_version"] == 1

    # Rejecting assessment sets claim status to requires_review
    rev = client.post(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/review",
        json={"decision": "reject", "review_note": "Needs stronger source."},
    ).json()
    assert rev["review_status"] == "rejected"

    intel_after = client.get(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/intelligence"
    ).json()
    assert intel_after["current_status"] == "requires_review"


def test_topic_detail_gap_lifecycle_and_phase3d_workspace_isolation(
    tmp_path: Path,
) -> None:
    client = _make_client(tmp_path)
    ws_a = {"X-Test-Workspace-Id": "ws-a"}
    ws_b = {"X-Test-Workspace-Id": "ws-b"}

    sid = client.post(
        "/api/v1/research-sessions",
        headers=ws_a,
        json={
            "title": "Gap & Topic Lifecycle",
            "original_task": "Analyze urban air pollution with zero uploaded sources.",
        },
    ).json()["id"]

    # Execution with 0 sources creates an explicit missing_sources gap
    client.post(
        f"/api/v1/research-sessions/{sid}/executions",
        headers=ws_a,
        json={"execution_mode": "demo", "run_async": False},
    )

    gaps = client.get(
        f"/api/v1/research-sessions/{sid}/research-gaps", headers=ws_a
    ).json()
    assert len(gaps) >= 1
    gid = gaps[0]["id"]

    upd = client.patch(
        f"/api/v1/research-sessions/{sid}/research-gaps/{gid}",
        headers=ws_a,
        json={"status": "resolved"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "resolved"

    # Cross-workspace isolation across all Phase 3D endpoints
    for url in (
        f"/api/v1/research-sessions/{sid}/topics",
        f"/api/v1/research-sessions/{sid}/research-gaps",
        f"/api/v1/research-sessions/{sid}/recommendations",
        f"/api/v1/research-sessions/{sid}/timeline",
        f"/api/v1/research-sessions/{sid}/coverage",
    ):
        assert client.get(url, headers=ws_b).status_code == 404
