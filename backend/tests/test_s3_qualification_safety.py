"""Unit tests for S3StorageBackend.exists() and safe scripts/qualify_object_storage.py."""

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

from app.services.storage_service import S3StorageBackend
from scripts.qualify_object_storage import run_object_storage_qualification


class _FakeS3Client:
    def __init__(
        self,
        *,
        fail_head_bucket: bool = False,
        fail_delete: bool = False,
        head_error_code: str | None = None,
        head_network_error: bool = False,
        get_error_code: str | None = None,
        get_network_error: bool = False,
        corrupt_download: bool = False,
        initial_objects: dict[str, bytes] | None = None,
    ) -> None:
        self.objects: dict[str, bytes] = dict(initial_objects or {})
        self.fail_head_bucket = fail_head_bucket
        self.fail_delete = fail_delete
        self.head_error_code = head_error_code
        self.head_network_error = head_network_error
        self.get_error_code = get_error_code
        self.get_network_error = get_network_error
        self.corrupt_download = corrupt_download
        self.deleted_keys: list[str] = []

    def head_bucket(self, Bucket: str) -> dict:
        if self.fail_head_bucket:
            raise ClientError({"Error": {"Code": "403", "Message": "Forbidden"}}, "HeadBucket")
        return {}

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> dict:
        self.objects[Key] = Body
        return {}

    def head_object(self, Bucket: str, Key: str) -> dict:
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
        "S3_BUCKET_NAME": "proofstack-test-bucket",
        "S3_ENDPOINT_URL": "https://example.supabase.co/storage/v1/s3",
        "S3_ACCESS_KEY_ID": "FAKE_ACCESS_KEY_DO_NOT_LEAK",
        "S3_SECRET_ACCESS_KEY": "FAKE_SECRET_KEY_DO_NOT_LEAK",
        "S3_REGION": "auto",
    }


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
    assert r1["object_key"] != r2["object_key"]
    assert r1["checks"]["cleanup_status"] == "CLEANUP_VERIFIED"
    assert r1["retained_object_key"] is None
    assert "sessions/existing/keep.txt" in fake.objects
    assert "sessions/existing/keep.txt" not in fake.deleted_keys
    dumped = json.dumps(r1)
    assert "FAKE_ACCESS_KEY_DO_NOT_LEAK" not in dumped
    assert "FAKE_SECRET_KEY_DO_NOT_LEAK" not in dumped


def test_qualify_object_storage_cleanup_runs_on_hash_mismatch_and_reports_failed_delete() -> None:
    # Hash mismatch still cleans up object cleanly
    fake_corrupt = _FakeS3Client(corrupt_download=True)
    rc_bad_hash, rep_bad_hash = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake_corrupt),
    )
    assert rc_bad_hash == 1
    assert rep_bad_hash["checks"]["sha256_match"] == "FAIL"
    assert rep_bad_hash["checks"]["cleanup_status"] == "CLEANUP_VERIFIED"
    assert len(fake_corrupt.objects) == 0

    # Delete failure retains key and reports CLEANUP_FAILED
    fake_del_fail = _FakeS3Client(fail_delete=True)
    rc_del_fail, rep_del_fail = run_object_storage_qualification(
        _valid_env(),
        backend_factory=lambda **kw: S3StorageBackend(bucket_name=kw["bucket_name"], client=fake_del_fail),
    )
    assert rc_del_fail == 1
    assert rep_del_fail["checks"]["delete"] == "FAIL"
    assert rep_del_fail["checks"]["cleanup_status"] == "CLEANUP_FAILED"
    assert rep_del_fail["retained_object_key"] == rep_del_fail["object_key"]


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
