"""Unit tests for S3StorageBackend and hardened scripts/qualify_object_storage.py."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys

from botocore.exceptions import ClientError
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import Settings
from app.services.storage_service import S3StorageBackend
from scripts.qualify_object_storage import run_object_storage_qualification, validate_https_endpoint


class _FakeS3Client:
    def __init__(
        self,
        *,
        fail_head_bucket: bool = False,
        fail_delete: bool = False,
        put_timeout_after_write: bool = False,
        head_error_code: str | None = None,
        head_network_error: bool = False,
        head_network_error_on_cleanup: bool = False,
        get_error_code: str | None = None,
        get_network_error: bool = False,
        corrupt_download: bool = False,
        sensitive_exception: bool = False,
        initial_objects: dict[str, bytes] | None = None,
    ) -> None:
        self.objects: dict[str, bytes] = dict(initial_objects or {})
        self.fail_head_bucket = fail_head_bucket
        self.fail_delete = fail_delete
        self.put_timeout_after_write = put_timeout_after_write
        self.head_error_code = head_error_code
        self.head_network_error = head_network_error
        self.head_network_error_on_cleanup = head_network_error_on_cleanup
        self.get_error_code = get_error_code
        self.get_network_error = get_network_error
        self.corrupt_download = corrupt_download
        self.sensitive_exception = sensitive_exception
        self.deleted_keys: list[str] = []
        self._head_calls = 0

    def head_bucket(self, Bucket: str) -> dict:
        if self.fail_head_bucket:
            if self.sensitive_exception:
                raise ClientError(
                    {
                        "Error": {
                            "Code": "403",
                            "Message": (
                                "Forbidden Authorization: Bearer FAKE_SECRET_KEY_DO_NOT_LEAK "
                                "Credential=FAKE_ACCESS_KEY_DO_NOT_LEAK/2026/s3/aws4_request"
                            ),
                        }
                    },
                    "HeadBucket",
                )
            raise ClientError({"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadBucket")
        return {}

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> dict:
        self.objects[Key] = Body
        if self.put_timeout_after_write:
            raise TimeoutError("Read timeout after remote write")
        return {}

    def head_object(self, Bucket: str, Key: str) -> dict:
        self._head_calls += 1
        if self.head_network_error_on_cleanup and self._head_calls >= 2:
            raise ConnectionError("Network error verifying deletion")
        if self.head_network_error:
            raise ConnectionError("Simulated network outage")
        if self.head_error_code:
            raise ClientError({"Error": {"Code": self.head_error_code, "Message": "Err"}}, "HeadObject")
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, "HeadObject")
        return {"ContentLength": len(self.objects[Key])}

    def get_object(self, Bucket: str, Key: str) -> dict:
        if self.get_network_error:
            raise ConnectionError("Simulated network outage during GetObject")
        if self.get_error_code:
            raise ClientError({"Error": {"Code": self.get_error_code, "Message": "Err"}}, "GetObject")
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "Not Found"}}, "GetObject")
        data = b"corrupted" if self.corrupt_download else self.objects[Key]
        return {"Body": io.BytesIO(data)}

    def delete_object(self, Bucket: str, Key: str) -> dict:
        if self.fail_delete:
            raise ClientError({"Error": {"Code": "AccessDenied", "Message": "Denied"}}, "DeleteObject")
        self.deleted_keys.append(Key)
        self.objects.pop(Key, None)
        return {}


def _valid_env() -> dict[str, str]:
    return {
        "S3_BUCKET_NAME": "proofstack-documents",
        "S3_ENDPOINT_URL": "https://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3",
        "S3_ACCESS_KEY_ID": "FAKE_ACCESS_KEY_DO_NOT_LEAK",
        "S3_SECRET_ACCESS_KEY": "FAKE_SECRET_KEY_DO_NOT_LEAK",
        "S3_REGION": "ap-south-1",
    }


def test_supabase_endpoint_validation_strict_rules() -> None:
    ok, _ = validate_https_endpoint("https://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3")
    assert ok is True

    invalid_urls = [
        "",
        "http://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3",
        "https:///storage/v1/s3",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co.evil.com/storage/v1/s3",
        "https://storage.supabase.co/storage/v1/s3",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co/wrong/path",
        "https://user:pass@abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3?x=1",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3#frag",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co:8443/storage/v1/s3",
        "https://127.0.0.1/storage/v1/s3",
        "https://[::1]/storage/v1/s3",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co/storage/v1/s3\n",
        "https://abcdefghijklmnopqrstuvwx.storage.supabase.co /storage/v1/s3",
    ]
    for bad in invalid_urls:
        valid, _msg = validate_https_endpoint(bad)
        assert valid is False, f"Expected rejection for {bad!r}"


def test_s3_backend_exists_distinguishes_404_from_403_and_network_errors() -> None:
    client = _FakeS3Client(initial_objects={"sessions/s1/a.txt": b"hello"})
    backend = S3StorageBackend(bucket_name="b", client=client)
    assert backend.exists("sessions/s1/a.txt") is True
    assert backend.exists("sessions/s1/missing.txt") is False

    denied = S3StorageBackend(bucket_name="b", client=_FakeS3Client(head_error_code="403"))
    with pytest.raises(ClientError):
        denied.exists("sessions/s1/a.txt")

    net_fail = S3StorageBackend(bucket_name="b", client=_FakeS3Client(head_network_error=True))
    with pytest.raises(ConnectionError):
        net_fail.exists("sessions/s1/a.txt")


def test_qualify_object_storage_missing_endpoint_returns_blocked() -> None:
    env = _valid_env()
    del env["S3_ENDPOINT_URL"]
    rc, report = run_object_storage_qualification(env)
    assert rc == 2
    assert report["status"] == "BLOCKED"
    assert "FAKE_SECRET_KEY_DO_NOT_LEAK" not in json.dumps(report)


def test_qualify_object_storage_invalid_endpoint_fails() -> None:
    env = _valid_env()
    env["S3_ENDPOINT_URL"] = "http://insecure.example.com"
    rc, report = run_object_storage_qualification(env)
    assert rc == 1
    assert report["checks"]["endpoint_validation"] == "FAIL"
    assert "ENDPOINT_INVALID" in report["error_categories"]


def test_qualify_object_storage_success_isolation_and_secret_redaction() -> None:
    fake = _FakeS3Client(initial_objects={"sessions/existing/keep.txt": b"do-not-delete"})
    rc1, r1 = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake),
    )
    rc2, r2 = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake),
    )
    assert rc1 == 0 and rc2 == 0
    assert r1["provider"] == "supabase_s3"
    assert r1["bucket_name"] == "proofstack-documents"
    assert r1["object_key"] != r2["object_key"]
    assert r1["checks"]["cleanup_status"] == "CLEANUP_VERIFIED"
    assert r1["retained_object_key"] is None
    assert "sessions/existing/keep.txt" in fake.objects
    assert "sessions/existing/keep.txt" not in fake.deleted_keys
    dumped = json.dumps(r1)
    assert "FAKE_ACCESS_KEY_DO_NOT_LEAK" not in dumped
    assert "FAKE_SECRET_KEY_DO_NOT_LEAK" not in dumped


def test_qualify_object_storage_upload_timeout_still_cleans_up_known_key() -> None:
    fake = _FakeS3Client(
        put_timeout_after_write=True,
        initial_objects={"sessions/existing/user-doc.txt": b"important"},
    )
    rc, report = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake),
    )
    assert rc == 1
    assert report["checks"]["upload"] == "FAIL"
    assert "UPLOAD_OUTCOME_UNKNOWN" in report["error_categories"]
    assert report["checks"]["delete"] == "PASS"
    assert report["checks"]["verified_absence"] == "PASS"
    assert report["checks"]["cleanup_status"] == "CLEANUP_VERIFIED"
    assert report["retained_object_key"] is None
    assert report["object_key"] in fake.deleted_keys
    assert "sessions/existing/user-doc.txt" in fake.objects


def test_qualify_object_storage_cleanup_runs_on_hash_mismatch_and_reports_failed_delete() -> None:
    fake_corrupt = _FakeS3Client(corrupt_download=True)
    rc_bad_hash, rep_bad_hash = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake_corrupt),
    )
    assert rc_bad_hash == 1
    assert rep_bad_hash["checks"]["sha256_match"] == "FAIL"
    assert "HASH_MISMATCH" in rep_bad_hash["error_categories"]
    assert rep_bad_hash["checks"]["cleanup_status"] == "CLEANUP_VERIFIED"
    assert len(fake_corrupt.objects) == 0

    fake_del_fail = _FakeS3Client(fail_delete=True)
    rc_del_fail, rep_del_fail = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake_del_fail),
    )
    assert rc_del_fail == 1
    assert rep_del_fail["checks"]["delete"] == "FAIL"
    assert "DELETE_FAILED" in rep_del_fail["error_categories"]
    assert rep_del_fail["checks"]["cleanup_status"] == "CLEANUP_FAILED"
    assert rep_del_fail["retained_object_key"] == rep_del_fail["object_key"]


def test_qualify_object_storage_cleanup_unknown_outcome_returns_exit_3() -> None:
    fake = _FakeS3Client(head_network_error_on_cleanup=True)
    rc, report = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake),
    )
    assert rc == 3
    assert report["status"] == "UNKNOWN_OUTCOME"
    assert report["checks"]["cleanup_status"] == "CLEANUP_UNKNOWN"
    assert "CLEANUP_VERIFICATION_FAILED" in report["error_categories"]
    assert report["retained_object_key"] == report["object_key"]


def test_qualify_object_storage_access_denied_and_sensitive_exception_redaction() -> None:
    fake = _FakeS3Client(fail_head_bucket=True, sensitive_exception=True)
    rc, report = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake),
    )
    assert rc == 1
    assert "BUCKET_ACCESS_DENIED" in report["error_categories"]
    dumped = json.dumps(report)
    assert "FAKE_ACCESS_KEY_DO_NOT_LEAK" not in dumped
    assert "FAKE_SECRET_KEY_DO_NOT_LEAK" not in dumped


def test_s3_backend_retrieve_preserves_non_404_errors() -> None:
    ok_backend = S3StorageBackend(
        bucket_name="b",
        client=_FakeS3Client(initial_objects={"sessions/s1/doc.txt": b"exact-bytes"}),
    )
    assert ok_backend.retrieve("sessions/s1/doc.txt") == b"exact-bytes"

    with pytest.raises(FileNotFoundError):
        ok_backend.retrieve("sessions/s1/missing.txt")

    denied_backend = S3StorageBackend(
        bucket_name="b",
        client=_FakeS3Client(get_error_code="AccessDenied"),
    )
    with pytest.raises(ClientError) as denied_exc:
        denied_backend.retrieve("sessions/s1/doc.txt")
    assert denied_exc.value.response["Error"]["Code"] == "AccessDenied"

    net_backend = S3StorageBackend(
        bucket_name="b",
        client=_FakeS3Client(get_network_error=True),
    )
    with pytest.raises(ConnectionError):
        net_backend.retrieve("sessions/s1/doc.txt")

    server_backend = S3StorageBackend(
        bucket_name="b",
        client=_FakeS3Client(get_error_code="InternalError"),
    )
    with pytest.raises(ClientError) as srv_exc:
        server_backend.retrieve("sessions/s1/doc.txt")
    assert srv_exc.value.response["Error"]["Code"] == "InternalError"


def test_config_production_s3_endpoint_validation() -> None:
    bad_cfg = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+psycopg://u:p@host/db",
        auth_secret_key="x" * 32,
        cors_allowed_origins="https://app.example.com",
        storage_backend="s3",
        s3_bucket_name="proofstack-documents",
        s3_endpoint_url="http://insecure.s3.example.com",
        s3_access_key_id="valid-access-key",
        s3_secret_access_key="valid-secret-key",
    )
    ok, issues = bad_cfg.validate_runtime()
    assert ok is False
    assert any("S3_ENDPOINT_URL" in issue for issue in issues)
