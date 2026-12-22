"""Phase 4.1 Acceptance Audit & Hardening tests: SSRF streaming/IPv6, recursive redaction, all 7 report types, and run edge cases."""

from pathlib import Path

from fastapi.testclient import TestClient
import httpx

from app.core.config import Settings, get_settings
from app.core.database import Base, build_engine
from app.main import create_app
from app.services.research_run_service import redact_secrets
from app.services.url_verification_service import verify_url_target


def _make_client(tmp_path: Path) -> TestClient:
    db_file = tmp_path / "phase41_audit.db"
    cfg = Settings(
        app_env="test",
        dev_database_url=f"sqlite:///{db_file.as_posix()}",
        upload_storage_dir=(tmp_path / "uploads").as_posix(),
        irys_blackboard_dir=(tmp_path / "blackboard").as_posix(),
        execution_mode="demo",
        irys_integration_mode="unconfigured",
    )
    engine = build_engine(cfg.effective_database_url)
    Base.metadata.create_all(bind=engine)
    engine.dispose()
    app = create_app(cfg)
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app)


def test_recursive_secret_redaction_covers_all_sensitive_keys_and_values() -> None:
    payload = {
        "api_key": "sk-123",
        "API_KEY": "sk-456",
        "nested": {
            "authorization": "Bearer secret-jwt",
            "bearer": "tok-abc",
            "access_token": "acc-1",
            "refresh_token": "ref-1",
            "password": "pw",
            "client_secret": "cs-1",
            "database_url": "postgresql://user:pass@db.internal:5432/prod",
            "connection_string": "Server=my;Password=pw;",
            "private_key": "-----BEGIN PRIVATE KEY-----",
            "safe_note": "ok",
        },
        "items": [
            {"raw_header": "Bearer inline-secret-token"},
            {"dsn_value": "postgres://admin:supersecret@host/db"},
        ],
    }
    redacted = redact_secrets(payload)
    assert redacted["api_key"] == "[REDACTED]"
    assert redacted["API_KEY"] == "[REDACTED]"
    for k in (
        "authorization",
        "bearer",
        "access_token",
        "refresh_token",
        "password",
        "client_secret",
        "database_url",
        "connection_string",
        "private_key",
    ):
        assert redacted["nested"][k] == "[REDACTED]"
    assert redacted["nested"]["safe_note"] == "ok"
    assert redacted["items"][0]["raw_header"] == "[REDACTED]"
    assert redacted["items"][1]["dsn_value"] == "[REDACTED]"


def test_ssrf_hardening_ipv6_control_chars_ports_loops_and_streaming_cap() -> None:
    blocked_or_invalid = [
        "http://[::1]/admin",
        "http://[::ffff:127.0.0.1]/admin",
        "http://[::ffff:10.0.0.1]/secret",
        "https://example.com/\nX-Injected: 1",
        "https://example.com:99999/test",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "data:text/plain,hello",
    ]
    for bad in blocked_or_invalid:
        res = verify_url_target(bad, fetch_remote=False)
        assert not res.valid, f"Expected rejection for {bad}"

    # Redirect loop detection
    def loop_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/a":
            return httpx.Response(302, headers={"location": "/b"})
        return httpx.Response(302, headers={"location": "/a"})

    with httpx.Client(transport=httpx.MockTransport(loop_handler), follow_redirects=False) as hc:
        loop_res = verify_url_target("https://example.com/a", fetch_remote=True, client=hc)
        assert not loop_res.valid
        assert loop_res.status == "blocked"
        assert "loop" in (loop_res.error or "").lower()

    # Streaming response > 2 MB must abort cleanly
    def big_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1024))

    with httpx.Client(transport=httpx.MockTransport(big_handler), follow_redirects=False) as hc:
        big_res = verify_url_target("https://example.com/huge", fetch_remote=True, client=hc)
        assert not big_res.valid
        assert big_res.status == "invalid"
        assert "2 MB" in (big_res.error or "")


def test_all_seven_report_types_run_state_guards_and_identical_comparison(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    headers = {"X-Test-Workspace-Id": "ws-audit"}

    sess = client.post(
        "/api/v1/research-sessions",
        json={
            "title": "Audit Full Report Matrix",
            "original_task": "Verify all 7 report types and run state transitions.",
        },
        headers=headers,
    ).json()
    sid = sess["id"]

    client.post(
        f"/api/v1/research-sessions/{sid}/sources",
        files={"file": ("evidence.txt", b"Solar inverter uptime is 99.4%.", "text/plain")},
        headers=headers,
    )
    run = client.post(
        f"/api/v1/research-sessions/{sid}/runs",
        json={"execution_mode": "demo"},
        headers=headers,
    ).json()

    # Cannot cancel an already completed run
    cancel_resp = client.post(f"/api/v1/research-runs/{run['id']}/cancel", headers=headers)
    assert cancel_resp.status_code == 409

    # Identical run comparison works deterministically
    comp = client.post(
        "/api/v1/research-runs/compare",
        json={"run_a_id": run["id"], "run_b_id": run["id"]},
        headers=headers,
    )
    assert comp.status_code == 200
    assert comp.json()["diff_payload"]["sources_added"] == []
    assert comp.json()["diff_payload"]["claims_added"] == []

    report_types = [
        "executive_research_summary",
        "full_evidence_backed_report",
        "claim_verification_audit",
        "contradiction_and_uncertainty_report",
        "source_provenance_and_verification_report",
        "research_run_comparison_report",
        "knowledge_graph_and_discovery_report",
    ]
    for rt in report_types:
        rep = client.post(
            f"/api/v1/research-runs/{run['id']}/reports",
            json={"report_type": rt, "report_format": "markdown"},
            headers=headers,
        )
        assert rep.status_code == 201, f"Failed for report_type={rt}"
        assert rep.json()["status"] == "completed"
        dl = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=headers)
        assert dl.status_code == 200
        assert dl.headers["X-Content-SHA256"] == rep.json()["content_hash"]
