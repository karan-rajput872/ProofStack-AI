"""Storage abstraction for uploaded research sources."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
import uuid


@dataclass(frozen=True)
class StoredObjectMetadata:
    storage_backend: str
    storage_reference: str
    size_bytes: int


class StorageBackend(Protocol):
    backend_name: str

    def save(self, session_id: str, extension: str, data: bytes) -> StoredObjectMetadata:
        ...

    def retrieve(self, storage_reference: str) -> bytes:
        ...

    def delete(self, storage_reference: str) -> bool:
        ...

    def exists(self, storage_reference: str) -> bool:
        ...

    def get_metadata(self, storage_reference: str) -> StoredObjectMetadata:
        ...

    def health_check(self) -> bool:
        ...


class LocalStorageBackend:
    """Local filesystem storage kept outside public frontend directories."""

    backend_name = "local"

    def __init__(self, root_dir: str) -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_reference: str) -> Path:
        target = (self._root / storage_reference).resolve()
        if not str(target).startswith(str(self._root)):
            raise ValueError("Invalid storage reference path.")
        return target

    def save(self, session_id: str, extension: str, data: bytes) -> StoredObjectMetadata:
        safe_session = "".join(c for c in session_id if c.isalnum() or c == "-")
        key = f"{safe_session}/{uuid.uuid4().hex}{extension.lower()}"
        target = self._safe_resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return StoredObjectMetadata(
            storage_backend=self.backend_name,
            storage_reference=key,
            size_bytes=len(data),
        )

    def retrieve(self, storage_reference: str) -> bytes:
        target = self._safe_resolve(storage_reference)
        if not target.is_file():
            raise FileNotFoundError("Stored source not found.")
        return target.read_bytes()

    def delete(self, storage_reference: str) -> bool:
        target = self._safe_resolve(storage_reference)
        if target.is_file():
            target.unlink()
            return True
        return False

    def exists(self, storage_reference: str) -> bool:
        return self._safe_resolve(storage_reference).is_file()

    def get_metadata(self, storage_reference: str) -> StoredObjectMetadata:
        target = self._safe_resolve(storage_reference)
        if not target.is_file():
            raise FileNotFoundError("Stored source not found.")
        return StoredObjectMetadata(
            storage_backend=self.backend_name,
            storage_reference=storage_reference,
            size_bytes=target.stat().st_size,
        )

    def health_check(self) -> bool:
        return self._root.is_dir()


class S3StorageBackend:
    """S3-compatible persistent object storage (Supabase Storage, Cloudflare R2, AWS S3)."""

    backend_name = "s3"

    def __init__(
        self,
        *,
        bucket_name: str,
        region_name: str = "auto",
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        client: object | None = None,
    ) -> None:
        self._bucket = bucket_name
        if client is not None:
            self._client = client
        else:
            import boto3

            self._client = boto3.client(
                "s3",
                region_name=region_name,
                endpoint_url=endpoint_url or None,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
            )

    def _safe_key(self, key: str) -> str:
        cleaned = key.lstrip("/")
        if not cleaned or ".." in cleaned.split("/"):
            raise ValueError("Invalid object storage key.")
        return cleaned

    def save_at_key(self, storage_reference: str, data: bytes) -> StoredObjectMetadata:
        """Store object bytes at an explicit, validated storage key."""
        key = self._safe_key(storage_reference)
        self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
        return StoredObjectMetadata(
            storage_backend=self.backend_name,
            storage_reference=key,
            size_bytes=len(data),
        )

    def save(self, session_id: str, extension: str, data: bytes) -> StoredObjectMetadata:
        safe_session = "".join(c for c in session_id if c.isalnum() or c == "-")
        key = f"sessions/{safe_session}/{uuid.uuid4().hex}{extension.lower()}"
        return self.save_at_key(key, data)

    def _is_not_found_error(self, exc: Exception) -> bool:
        if isinstance(exc, (FileNotFoundError, KeyError)):
            return True
        response = getattr(exc, "response", None)
        if isinstance(response, dict):
            err_code = str(response.get("Error", {}).get("Code", ""))
            http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            if err_code in {"404", "NoSuchKey", "NotFound"} or http_status == 404:
                return True
        return False

    def retrieve(self, storage_reference: str) -> bytes:
        key = self._safe_key(storage_reference)
        try:
            resp = self._client.get_object(Bucket=self._bucket, Key=key)
            return resp["Body"].read()
        except Exception as exc:
            if self._is_not_found_error(exc):
                raise FileNotFoundError(f"Stored object not found: {type(exc).__name__}") from exc
            raise

    def delete(self, storage_reference: str) -> bool:
        key = self._safe_key(storage_reference)
        self._client.delete_object(Bucket=self._bucket, Key=key)
        return True

    def exists(self, storage_reference: str) -> bool:
        key = self._safe_key(storage_reference)
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except Exception as exc:
            if self._is_not_found_error(exc):
                return False
            raise

    def get_metadata(self, storage_reference: str) -> StoredObjectMetadata:
        key = self._safe_key(storage_reference)
        try:
            resp = self._client.head_object(Bucket=self._bucket, Key=key)
            return StoredObjectMetadata(
                storage_backend=self.backend_name,
                storage_reference=key,
                size_bytes=int(resp.get("ContentLength", 0)),
            )
        except Exception as exc:
            raise FileNotFoundError(f"Stored object not found: {type(exc).__name__}") from exc

    def generate_presigned_download_url(
        self, storage_reference: str, *, expires_in: int = 300
    ) -> str:
        key = self._safe_key(storage_reference)
        return str(
            self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires_in,
            )
        )

    def health_check(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self._bucket)
            return True
        except Exception:
            return False


def build_storage_backend(settings) -> LocalStorageBackend | S3StorageBackend:
    """Instantiate the configured storage backend (local or S3-compatible)."""
    backend = getattr(settings, "storage_backend", "local")
    if backend == "s3":
        if not settings.s3_bucket_name:
            raise ValueError("STORAGE_BACKEND=s3 requires S3_BUCKET_NAME.")
        return S3StorageBackend(
            bucket_name=settings.s3_bucket_name,
            region_name=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        )
    if backend == "local":
        return LocalStorageBackend(settings.upload_storage_dir)
    raise ValueError(f"Unsupported STORAGE_BACKEND '{backend}'.")
