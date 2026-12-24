"""Phase 3B tests: Relationship discovery, AI candidate validation, review workflow, and isolation."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app


def _make_client(
    tmp_path: Path, *, openai_key: str | None = None
) -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "phase3b.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    cfg = Settings(
        _env_file=None,
        app_env="test",
        dev_database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        irys_blackboard_dir=str(tmp_path / "blackboards"),
        llm_provider="openai" if openai_key else "none",
        gemini_api_key=None,
        openai_api_key=openai_key,
        anthropic_api_key=None,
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


def test_alembic_0003_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_3b.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(db_url)
    assert "kg_relationship_candidates" in set(inspect(engine).get_table_names())
    engine.dispose()

    command.downgrade(alembic_cfg, "0002_phase3_knowledge_graph")
    engine2 = build_engine(db_url)
    tables_after = set(inspect(engine2).get_table_names())
    assert "kg_relationship_candidates" not in tables_after
    assert "kg_nodes" in tables_after
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_deterministic_discovery_dedup_and_review_workflow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for var in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "LLM_PROVIDER", "EXECUTION_MODE"):
        monkeypatch.delenv(var, raising=False)
    get_settings.cache_clear()

    client, _ = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Air Pollution Discovery",
            "original_task": "Discover relationships in urban air quality evidence.",
        },
    ).json()["id"]

    # Two sources with high overlapping tokens for deterministic SIMILAR_TO candidate
    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "doc1.txt",
                b"Urban traffic emissions increase particulate matter concentration in dense metropolitan corridors.",
                "text/plain",
            )
        },
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={
            "file": (
                "doc2.txt",
                b"Dense metropolitan corridors experience higher particulate matter concentration from urban traffic emissions.",
                "text/plain",
            )
        },
    )

    # Discovery without LLM key still runs deterministic rules & reports provider_unavailable if include_ai=True
    d1 = client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/discover-relationships",
        json={"include_ai": True},
    )
    assert d1.status_code == 200
    r1 = d1.json()
    assert r1["candidates_created"] >= 1
    assert r1["ai_status"] == "provider_unavailable"

    # Second run deduplicates existing candidate
    d2 = client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/discover-relationships",
        json={"include_ai": False},
    ).json()
    assert d2["candidates_created"] == 0
    assert d2["candidates_deduped"] >= 1

    # List & accept candidate
    cands = client.get(f"/api/v1/research-sessions/{sid}/relationships?review_status=pending").json()
    assert len(cands) >= 1
    cid = cands[0]["id"]

    accept_resp = client.post(
        f"/api/v1/research-sessions/{sid}/relationships/{cid}/review",
        json={"decision": "accept"},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["candidate"]["review_status"] == "accepted"
    assert accept_resp.json()["candidate"]["reviewed_by"] == "dev-workspace"
    assert accept_resp.json()["edge"]["relationship_type"] == "SIMILAR_TO"

    # Repeated acceptance does not fail or duplicate edges
    accept_again = client.post(
        f"/api/v1/research-sessions/{sid}/relationships/{cid}/review",
        json={"decision": "accept"},
    )
    assert accept_again.status_code == 200
    graph = client.get(
        f"/api/v1/research-sessions/{sid}/knowledge-graph?relationship_type=SIMILAR_TO"
    ).json()
    assert graph["edge_count"] == 1


def test_ai_candidate_validation_and_rejection_and_error_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = _make_client(tmp_path, openai_key="sk-test-key")
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "AI Discovery Test",
            "original_task": "Test mocked AI relationship proposals and validation.",
        },
    ).json()["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("a.txt", b"Bus electrification lowers NO2.", "text/plain")},
    )
    client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/sync"
    )
    nodes = client.get(f"/api/v1/research-sessions/{sid}/knowledge-graph").json()["nodes"]
    assert len(nodes) >= 2
    n0, n1 = nodes[0]["id"], nodes[1]["id"]

    # 1. Mock AI returning 1 valid proposal + 3 invalid proposals (self-edge, cross-workspace/unknown, bad type)
    def _mock_ai_mixed(*args, **kwargs):
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"proposals": ['
                                f'{{"source_node_id": "{n0}", "target_node_id": "{n1}", "proposed_relationship_type": "RELATES_TO", "explanation": "Both belong to the air quality study.", "confidence": 0.78}},'
                                f'{{"source_node_id": "{n0}", "target_node_id": "{n0}", "proposed_relationship_type": "RELATES_TO", "explanation": "Self edge should fail.", "confidence": 0.5}},'
                                f'{{"source_node_id": "{n0}", "target_node_id": "unknown-node", "proposed_relationship_type": "RELATES_TO", "explanation": "Unknown node should fail.", "confidence": 0.5}},'
                                f'{{"source_node_id": "{n0}", "target_node_id": "{n1}", "proposed_relationship_type": "BAD_TYPE", "explanation": "Bad type.", "confidence": 0.5}}'
                                "]}"
                            )
                        }
                    }
                ]
            },
            request=httpx.Request("POST", "https://api.openai.com/v1/chat/completions"),
        )

    monkeypatch.setattr(httpx, "post", _mock_ai_mixed)
    res = client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/discover-relationships",
        json={"include_ai": True},
    ).json()
    assert res["ai_status"] == "completed"
    assert res["candidates_created"] == 1
    assert len(res["warnings"]) == 3

    # Reject the AI candidate and confirm audit history preserved
    cands = client.get(f"/api/v1/research-sessions/{sid}/relationships").json()
    ai_cand = [c for c in cands if c["discovery_method"] == "AI-assisted"][0]
    rej = client.post(
        f"/api/v1/research-sessions/{sid}/relationships/{ai_cand['id']}/review",
        json={"decision": "reject", "rejection_reason": "Too generic"},
    ).json()
    assert rej["candidate"]["review_status"] == "rejected"
    assert rej["candidate"]["rejection_reason"] == "Too generic"
    assert rej["edge"] is None

    # 2. Mock AI timeout -> graceful failed status
    def _mock_timeout(*args, **kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(httpx, "post", _mock_timeout)
    res_to = client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/discover-relationships",
        json={"include_ai": True},
    ).json()
    assert res_to["ai_status"] == "failed"
    assert any("timed out" in w for w in res_to["warnings"])

    # 3. Configured provider raising an exception with secret-like text -> failed & redacted
    def _mock_secret_err(*args, **kwargs):
        raise RuntimeError("https://api.openai.com?api_key=sk-secret-leak-999")

    monkeypatch.setattr(httpx, "post", _mock_secret_err)
    res_err = client.post(
        f"/api/v1/research-sessions/{sid}/knowledge-graph/discover-relationships",
        json={"include_ai": True},
    ).json()
    assert res_err["ai_status"] == "failed"
    assert all("sk-secret-leak-999" not in w for w in res_err["warnings"])


def test_relationship_workspace_isolation(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    ws_a = {"X-Test-Workspace-Id": "ws-a"}
    ws_b = {"X-Test-Workspace-Id": "ws-b"}

    sid_a = client.post(
        "/api/v1/research-sessions",
        headers=ws_a,
        json={"title": "WS A", "original_task": "Private task A."},
    ).json()["id"]

    assert (
        client.get(
            f"/api/v1/research-sessions/{sid_a}/relationships", headers=ws_b
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/research-sessions/{sid_a}/knowledge-graph/discover-relationships",
            headers=ws_b,
            json={"include_ai": False},
        ).status_code
        == 404
    )
