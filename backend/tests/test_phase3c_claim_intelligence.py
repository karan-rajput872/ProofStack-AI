"""Phase 3C tests: Claim intelligence, deduplication, assessment versioning, and review."""

import hashlib
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.main import create_app
from app.models.research import (
    ClaimEvidenceLink,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchSource,
)


def _make_client(tmp_path: Path) -> tuple[TestClient, sessionmaker]:
    db_file = tmp_path / "phase3c.db"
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


def test_alembic_0004_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_3c.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(db_url)
    assert "claim_assessments" in set(inspect(engine).get_table_names())
    engine.dispose()

    command.downgrade(alembic_cfg, "0003_phase3b_candidates")
    engine2 = build_engine(db_url)
    assert "claim_assessments" not in set(inspect(engine2).get_table_names())
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_claim_assessment_dedup_versioning_and_review(tmp_path: Path) -> None:
    client, factory = _make_client(tmp_path)
    sid = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Claim Intelligence Study",
            "original_task": "Evaluate claim support and duplicate source handling.",
        },
    ).json()["id"]

    db = factory()
    try:
        s1 = ResearchSource(
            session_id=sid,
            original_filename="s1.txt",
            normalized_filename="s1.txt",
            mime_type="text/plain",
            file_size_bytes=50,
            sha256_checksum="1" * 64,
            storage_reference="s1.txt",
        )
        s2 = ResearchSource(
            session_id=sid,
            original_filename="s2_copy.txt",
            normalized_filename="s2_copy.txt",
            mime_type="text/plain",
            file_size_bytes=50,
            sha256_checksum="2" * 64,
            storage_reference="s2.txt",
        )
        s3 = ResearchSource(
            session_id=sid,
            original_filename="s3_independent.txt",
            normalized_filename="s3_independent.txt",
            mime_type="text/plain",
            file_size_bytes=60,
            sha256_checksum="3" * 64,
            storage_reference="s3.txt",
        )
        db.add_all([s1, s2, s3])
        db.flush()

        dup_text = "Electric buses reduce urban NO2 emissions."
        dup_hash = hashlib.sha256(dup_text.encode()).hexdigest()
        ind_text = "Independent corridor monitoring confirms NO2 drop after bus electrification."
        ind_hash = hashlib.sha256(ind_text.encode()).hexdigest()

        ev1 = EvidenceRecord(
            session_id=sid,
            source_id=s1.id,
            text=dup_text,
            normalized_text=dup_text,
            section_reference="Sec 1",
            content_hash=dup_hash,
            extraction_method="txt_utf8",
        )
        ev2_dup = EvidenceRecord(
            session_id=sid,
            source_id=s2.id,
            text=dup_text,
            normalized_text=dup_text,
            section_reference="Sec 1",
            content_hash=dup_hash,
            extraction_method="txt_utf8",
        )
        ev3_ind = EvidenceRecord(
            session_id=sid,
            source_id=s3.id,
            text=ind_text,
            normalized_text=ind_text,
            section_reference="Sec 2",
            content_hash=ind_hash,
            extraction_method="txt_utf8",
        )
        claim = ResearchClaim(
            session_id=sid,
            claim_text="Bus electrification reduces urban NO2.",
        )
        claim_empty = ResearchClaim(
            session_id=sid,
            claim_text="Unsupported claim with zero evidence.",
        )
        db.add_all([ev1, ev2_dup, ev3_ind, claim, claim_empty])
        db.flush()

        # Link ev1 + duplicate ev2_dup -> only 1 independent source!
        db.add_all(
            [
                ClaimEvidenceLink(
                    claim_id=claim.id, evidence_id=ev1.id, relationship_type="supports"
                ),
                ClaimEvidenceLink(
                    claim_id=claim.id, evidence_id=ev2_dup.id, relationship_type="supports"
                ),
            ]
        )
        db.commit()
        cid = claim.id
        cid_empty = claim_empty.id
        ev3_id = ev3_ind.id
    finally:
        db.close()

    # 1. Empty claim -> insufficient_evidence
    a_empty = client.post(
        f"/api/v1/research-sessions/{sid}/claims/{cid_empty}/assessments"
    ).json()
    assert a_empty["status"] == "insufficient_evidence"

    # 2. v1 assessment with duplicate content -> partially_supported (only 1 independent source!)
    a1 = client.post(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/assessments"
    ).json()
    assert a1["assessment_version"] == 1
    assert a1["status"] == "partially_supported"
    assert a1["evidence_summary"]["independent_source_count"] == 1
    assert a1["evidence_summary"]["duplicate_content_count"] == 1
    assert a1["evidence_summary"]["source_reliability"] == "unknown"

    # 3. Add independent 2nd source -> v2 assessment becomes supported while v1 history remains!
    db2 = factory()
    try:
        db2.add(
            ClaimEvidenceLink(
                claim_id=cid, evidence_id=ev3_id, relationship_type="supports"
            )
        )
        db2.commit()
    finally:
        db2.close()

    a2 = client.post(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/assessments"
    ).json()
    assert a2["assessment_version"] == 2
    assert a2["status"] == "supported"
    assert a2["evidence_summary"]["independent_source_count"] == 2

    history = client.get(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/assessments"
    ).json()
    assert len(history) == 2
    assert [h["assessment_version"] for h in history] == [2, 1]

    # 4. Human review preserves automated reasoning
    rev = client.post(
        f"/api/v1/research-sessions/{sid}/claims/{cid}/review",
        json={"decision": "accept", "review_note": "Verified two independent sources."},
    ).json()
    assert rev["review_status"] == "accepted"
    assert rev["reviewed_by"] == "dev-workspace"

    # 5. Contradiction intelligence + workspace isolation
    db3 = factory()
    try:
        db3.add(
            ContradictionRecord(
                session_id=sid,
                claim_a_id=cid,
                evidence_a_id=ev3_id,
                reason="Suburban corridor showed different outcome.",
                temporal_or_scope_note="12-month vs 36-month window",
            )
        )
        db3.commit()
    finally:
        db3.close()

    cons = client.get(
        f"/api/v1/research-sessions/{sid}/contradictions/intelligence"
    ).json()
    assert len(cons) == 1
    assert cons[0]["source_a_filename"] == "s3_independent.txt"

    # Other workspace receives 404
    assert (
        client.get(
            f"/api/v1/research-sessions/{sid}/claims/{cid}/intelligence",
            headers={"X-Test-Workspace-Id": "other-ws"},
        ).status_code
        == 404
    )
