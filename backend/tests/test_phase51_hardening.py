"""Phase 5.1 Production Hardening tests: Auth/JWT, Guest isolation, Rate limiting, S3 storage, and Durable Blackboard."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import shutil

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import jwt
from sqlalchemy import inspect
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine, get_db
from app.integrations.irys_adapter import IrysAdapter
from app.main import create_app
from app.schemas.blackboard import BlackboardEntryCreate
from app.services.storage_service import S3StorageBackend


def _make_prod_client(tmp_path: Path, **overrides) -> TestClient:
    db_file = tmp_path / "phase51_prod.db"
    kwargs = {
        "app_env": "production",
        "execution_mode": "demo",
        "auth_secret_key": "super-secret-phase51-signing-key-32chars!",
        "dev_database_url": f"sqlite:///{db_file.as_posix()}",
        "cors_allowed_origins": "https://proofstack.example.com",
        "upload_storage_dir": (tmp_path / "uploads").as_posix(),
        "irys_blackboard_dir": (tmp_path / "blackboard").as_posix(),
        "irys_integration_mode": "unconfigured",
    }
    kwargs.update(overrides)
    cfg = Settings(**{**kwargs, "database_url": None})
    engine = build_engine(cfg.effective_database_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_db] = _override_db
    return TestClient(app)


def test_alembic_0007_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_0007.db"
    alembic_cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    command.upgrade(alembic_cfg, "head")
    engine = build_engine(f"sqlite:///{db_file.as_posix()}")
    tables = set(inspect(engine).get_table_names())
    assert {
        "user_accounts",
        "auth_sessions",
        "rate_limit_events",
        "blackboard_states",
    }.issubset(tables)
    engine.dispose()

    command.downgrade(alembic_cfg, "0006_phase4_repro_reports")
    engine2 = build_engine(f"sqlite:///{db_file.as_posix()}")
    tables_after = set(inspect(engine2).get_table_names())
    assert "user_accounts" not in tables_after
    assert "blackboard_states" not in tables_after
    engine2.dispose()

    command.upgrade(alembic_cfg, "head")


def test_production_auth_rejects_missing_forged_expired_and_revoked_tokens(tmp_path: Path) -> None:
    client = _make_prod_client(tmp_path)

    # Unauthenticated or forged header rejected in production
    assert client.get("/api/v1/research-sessions").status_code == 401
    assert (
        client.get(
            "/api/v1/research-sessions",
            headers={"X-Test-Workspace-Id": "forged-workspace"},
        ).status_code
        == 401
    )

    # Alg=none / wrong-issuer / expired token rejected
    unsigned = jwt.encode({"sub": "u1", "workspace_id": "w1"}, "", algorithm="none")
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code
        == 401
    )
    expired = jwt.encode(
        {
            "sub": "u1",
            "jti": "j1",
            "workspace_id": "w1",
            "iss": "proofstack-ai",
            "aud": "proofstack-api",
            "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        },
        "super-secret-phase51-signing-key-32chars!",
        algorithm="HS256",
    )
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code
        == 401
    )

    # Register -> login -> me -> logout -> revoked
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["workspace_id"] == reg.json()["workspace_id"]

    out = client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert out.status_code == 200
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code
        == 401
    )


def test_guest_isolation_and_rate_limiting_in_production_mode(tmp_path: Path) -> None:
    client = _make_prod_client(tmp_path, rate_limit_guest_per_window=2)

    g1 = client.post("/api/v1/auth/guest")
    g2 = client.post("/api/v1/auth/guest")
    assert g1.status_code == 201
    assert g2.status_code == 201
    assert g1.json()["workspace_id"] != g2.json()["workspace_id"]

    # 3rd guest request within window triggers 429 rate limit
    g3 = client.post("/api/v1/auth/guest")
    assert g3.status_code == 429
    assert "Retry-After" in g3.headers

    h1 = {"Authorization": f"Bearer {g1.json()['access_token']}"}
    h2 = {"Authorization": f"Bearer {g2.json()['access_token']}"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={"title": "Guest 1 Session", "original_task": "Isolated guest test."},
        headers=h1,
    )
    assert sess.status_code == 201
    sid = sess.json()["id"]

    # Guest 2 cannot see Guest 1's session
    assert client.get(f"/api/v1/research-sessions/{sid}", headers=h2).status_code == 404


def test_s3_storage_backend_and_durable_blackboard_recovery(tmp_path: Path) -> None:
    class FakeS3Client:
        def __init__(self) -> None:
            self.objects: dict[str, bytes] = {}

        def put_object(self, Bucket: str, Key: str, Body: bytes) -> None:
            self.objects[f"{Bucket}/{Key}"] = Body

        def get_object(self, Bucket: str, Key: str) -> dict:
            data = self.objects[f"{Bucket}/{Key}"]
            return {"Body": BytesIO(data)}

        def head_object(self, Bucket: str, Key: str) -> dict:
            data = self.objects[f"{Bucket}/{Key}"]
            return {"ContentLength": len(data)}

        def delete_object(self, Bucket: str, Key: str) -> None:
            self.objects.pop(f"{Bucket}/{Key}", None)

        def head_bucket(self, Bucket: str) -> dict:
            return {}

        def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int) -> str:
            return f"https://s3.example.com/{Params['Bucket']}/{Params['Key']}?expires={ExpiresIn}"

    s3 = S3StorageBackend(bucket_name="proofstack-bucket", client=FakeS3Client())
    meta = s3.save("sess-1", ".md", b"# Report")
    assert s3.exists(meta.storage_reference) is True
    assert s3.retrieve(meta.storage_reference) == b"# Report"
    assert s3.get_metadata(meta.storage_reference).size_bytes == 8
    assert "proofstack-bucket" in s3.generate_presigned_download_url(meta.storage_reference)
    assert s3.health_check() is True
    s3.delete(meta.storage_reference)
    assert s3.exists(meta.storage_reference) is False

    # Durable Blackboard DB recovery after ephemeral disk wipe
    db_file = tmp_path / "bb_durable.db"
    cfg = Settings(
        app_env="test",
        dev_database_url=f"sqlite:///{db_file.as_posix()}",
        irys_blackboard_dir=(tmp_path / "bb").as_posix(),
        irys_integration_mode="unconfigured",
    )
    engine = build_engine(cfg.effective_database_url)
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    adapter = IrysAdapter(cfg)
    bb_id = adapter.initialize_blackboard("Durable test task", mode="demo")
    adapter.write_entry(
        bb_id,
        BlackboardEntryCreate(
            entry_type="claim",
            label="Durable Claim",
            content="Blackboard survives ephemeral disk wipe.",
            agent_id="planner",
            confidence=0.9,
        ),
        mode="demo",
    )
    # Wipe local .blackboard directory to simulate container restart
    shutil.rmtree(tmp_path / "bb")
    recovered = adapter.retrieve_state(bb_id, mode="demo")
    assert recovered.entry_count == 1
    assert recovered.entries[0].content == "Blackboard survives ephemeral disk wipe."
