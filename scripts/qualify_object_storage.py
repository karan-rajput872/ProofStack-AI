"""S3 / Supabase object storage external qualification runner (Workstream C).

Requires all four configuration values:
  - S3_BUCKET_NAME
  - S3_ENDPOINT_URL (validated Supabase HTTPS URL; never falls back to AWS S3)
  - S3_ACCESS_KEY_ID
  - S3_SECRET_ACCESS_KEY
S3_REGION defaults to 'auto'. Never prints credentials or secrets.

Returns exit code:
  0 = PASS (all checks + verified cleanup)
  1 = FAIL
  2 = BLOCKED (credentials or endpoint not configured)
  3 = UNKNOWN_OUTCOME (upload or cleanup outcome could not be verified)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import sys
from typing import Any, Callable
from urllib.parse import urlsplit
import uuid

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_SUPABASE_HOST_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.storage\.supabase\.co$")


def validate_https_endpoint(endpoint_url: str | None) -> tuple[bool, str]:
    """Validate that endpoint_url matches Supabase S3 HTTPS endpoint requirements."""
    if not endpoint_url or not endpoint_url.strip():
        return False, "Endpoint URL is empty."
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in endpoint_url):
        return False, "Endpoint URL contains whitespace or control characters."
    cleaned = endpoint_url

    parsed = urlsplit(cleaned)
    if parsed.scheme.lower() != "https":
        return False, "Endpoint URL must use https://."
    if parsed.username is not None or parsed.password is not None:
        return False, "Endpoint URL must not contain embedded credentials."
    if parsed.query or parsed.fragment:
        return False, "Endpoint URL must not contain a query string or fragment."
    if parsed.port is not None or ":" in parsed.netloc:
        return False, "Endpoint URL must not specify a custom port."

    host = (parsed.hostname or "").lower()
    if not host:
        return False, "Endpoint URL must include a valid host."
    try:
        ipaddress.ip_address(host)
        return False, "Endpoint URL must use a DNS hostname, not an IP literal."
    except ValueError:
        pass

    if not _SUPABASE_HOST_RE.fullmatch(host):
        return False, "Endpoint host must match <project-ref>.storage.supabase.co."
    if parsed.path != "/storage/v1/s3":
        return False, "Endpoint path must be /storage/v1/s3."
    return True, "Valid Supabase HTTPS endpoint."


def _sanitize_error(exc: BaseException, secrets: list[str]) -> str:
    """Sanitize exception text so credentials, keys, and auth headers never appear in reports."""
    msg = f"{type(exc).__name__}: {exc}"
    for secret in secrets:
        if secret:
            msg = msg.replace(secret, "[REDACTED]")
    msg = re.sub(r"https?://[^\s\"']+", "[REDACTED_URL]", msg, flags=re.IGNORECASE)
    msg = re.sub(r"(Bearer|AWS4-HMAC-SHA256)\s+[^\s,;]+", r"\1 [REDACTED]", msg, flags=re.IGNORECASE)
    msg = re.sub(r"(Credential|Signature|AccessKeyId|SecretAccessKey)=[^\s,;&]+", r"\1=[REDACTED]", msg, flags=re.IGNORECASE)
    return msg


def _classify_exception(exc: BaseException, default_category: str) -> str:
    response = getattr(exc, "response", None)
    if isinstance(response, dict):
        code = str(response.get("Error", {}).get("Code", "")).lower()
        http_status = response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in {"accessdenied", "forbidden", "invalidaccesskeyid", "signaturedoesnotmatch", "403"} or http_status in (401, 403):
            return "BUCKET_ACCESS_DENIED"
    if isinstance(exc, (TimeoutError, ConnectionError, OSError)):
        return "NETWORK_ERROR" if default_category != "UPLOAD_FAILED" else "UPLOAD_OUTCOME_UNKNOWN"
    exc_name = type(exc).__name__.lower()
    if any(tok in exc_name for tok in ("timeout", "connect", "endpoint", "network")):
        return "NETWORK_ERROR" if default_category != "UPLOAD_FAILED" else "UPLOAD_OUTCOME_UNKNOWN"
    return default_category


def run_object_storage_qualification(
    env: dict[str, str] | None = None,
    *,
    backend_factory: Callable[..., Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    source_env = env if env is not None else dict(os.environ)

    bucket = (source_env.get("S3_BUCKET_NAME") or "").strip()
    endpoint = (source_env.get("S3_ENDPOINT_URL") or "").strip()
    access_key = (source_env.get("S3_ACCESS_KEY_ID") or "").strip()
    secret_key = (source_env.get("S3_SECRET_ACCESS_KEY") or "").strip()
    region = (source_env.get("S3_REGION") or "auto").strip() or "auto"
    secrets = [access_key, secret_key, endpoint]

    missing = [
        name
        for name, val in (
            ("S3_BUCKET_NAME", bucket),
            ("S3_ENDPOINT_URL", endpoint),
            ("S3_ACCESS_KEY_ID", access_key),
            ("S3_SECRET_ACCESS_KEY", secret_key),
        )
        if not val
    ]
    if missing:
        return 2, {
            "component": "object_storage",
            "provider": "supabase_s3",
            "bucket_name": bucket or None,
            "qualification_type": "external_live",
            "status": "BLOCKED",
            "reason": f"BLOCKED — REAL OBJECT STORAGE NOT CONFIGURED (missing: {', '.join(missing)})",
            "missing_config": missing,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    checks: dict[str, str] = {
        "endpoint_validation": "NOT_RUN",
        "health_check": "NOT_RUN",
        "upload": "NOT_RUN",
        "exists": "NOT_RUN",
        "download": "NOT_RUN",
        "sha256_match": "NOT_RUN",
        "delete": "NOT_RUN",
        "verified_absence": "NOT_RUN",
        "cleanup_status": "NOT_NEEDED",
    }
    error_categories: list[str] = []

    ep_ok, ep_reason = validate_https_endpoint(endpoint)
    if not ep_ok:
        checks["endpoint_validation"] = "FAIL"
        error_categories.append("ENDPOINT_INVALID")
        return 1, {
            "component": "object_storage",
            "provider": "supabase_s3",
            "bucket_name": bucket,
            "qualification_type": "external_live",
            "status": "FAIL",
            "error": ep_reason,
            "error_categories": error_categories,
            "checks": checks,
            "retained_object_key": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    checks["endpoint_validation"] = "PASS"

    from app.services.storage_service import S3StorageBackend

    factory = backend_factory or S3StorageBackend
    backend = factory(
        bucket_name=bucket,
        region_name=region,
        endpoint_url=endpoint,
        access_key_id=access_key,
        secret_access_key=secret_key,
    )

    run_id = uuid.uuid4().hex
    qual_session = f"qual-{run_id[:12]}"
    expected_prefix = f"sessions/{qual_session}/"
    known_key = f"{expected_prefix}{uuid.uuid4().hex}.txt"
    payload = f"proofstack-s3-qual-{run_id}".encode("utf-8")
    expected_sha = hashlib.sha256(payload).hexdigest()

    key_ref: str = known_key
    upload_attempted = False
    upload_confirmed = False
    retained_object_key: str | None = None
    errors: dict[str, str] = {}

    try:
        hc_ok = bool(backend.health_check())
        checks["health_check"] = "PASS" if hc_ok else "FAIL"
        if not hc_ok:
            error_categories.append("BUCKET_ACCESS_DENIED")
            raise RuntimeError("Bucket health_check returned False.")

        upload_attempted = True
        if hasattr(backend, "save_at_key"):
            meta = backend.save_at_key(known_key, payload)
        else:
            meta = backend.save(qual_session, ".txt", payload)
        key_ref = meta.storage_reference
        if not key_ref.startswith(expected_prefix):
            checks["upload"] = "FAIL"
            error_categories.append("UPLOAD_FAILED")
            raise RuntimeError("Uploaded key did not match qualification prefix.")
        upload_confirmed = True
        checks["upload"] = "PASS"

        exists_ok = bool(backend.exists(key_ref))
        checks["exists"] = "PASS" if exists_ok else "FAIL"
        if not exists_ok:
            error_categories.append("READBACK_FAILED")
            raise RuntimeError("Uploaded qualification object not found via exists().")

        got = backend.retrieve(key_ref)
        checks["download"] = "PASS"
        sha_ok = hashlib.sha256(got).hexdigest() == expected_sha
        checks["sha256_match"] = "PASS" if sha_ok else "FAIL"
        if not sha_ok:
            error_categories.append("HASH_MISMATCH")
            raise RuntimeError("Downloaded payload SHA-256 mismatch.")
    except Exception as exc:
        if not error_categories:
            if not upload_attempted:
                cat = _classify_exception(exc, "BUCKET_ACCESS_DENIED")
            elif not upload_confirmed:
                cat = _classify_exception(exc, "UPLOAD_FAILED")
            elif checks["download"] != "PASS":
                cat = _classify_exception(exc, "READBACK_FAILED")
            else:
                cat = _classify_exception(exc, "READBACK_FAILED")
            error_categories.append(cat)
        errors["qualification_error"] = _sanitize_error(exc, secrets)
        for k in ("health_check", "upload", "exists", "download", "sha256_match"):
            if checks[k] == "NOT_RUN":
                checks[k] = "FAIL" if k == "upload" and upload_attempted and not upload_confirmed else "SKIPPED"
    finally:
        if upload_confirmed or upload_attempted:
            try:
                deleted = bool(backend.delete(key_ref))
                checks["delete"] = "PASS" if deleted else "FAIL"
                if not deleted:
                    error_categories.append("DELETE_FAILED")
            except Exception as exc:
                checks["delete"] = "FAIL"
                error_categories.append("DELETE_FAILED")
                cat = _classify_exception(exc, "DELETE_FAILED")
                if cat != "DELETE_FAILED":
                    error_categories.append(cat)
                errors["delete_error"] = _sanitize_error(exc, secrets)

            try:
                still_exists = bool(backend.exists(key_ref))
                if not still_exists and checks["delete"] == "PASS":
                    checks["verified_absence"] = "PASS"
                    checks["cleanup_status"] = "CLEANUP_VERIFIED"
                else:
                    checks["verified_absence"] = "FAIL"
                    checks["cleanup_status"] = "CLEANUP_FAILED"
                    retained_object_key = key_ref
                    if "CLEANUP_VERIFICATION_FAILED" not in error_categories:
                        error_categories.append("CLEANUP_VERIFICATION_FAILED")
            except Exception as exc:
                checks["verified_absence"] = "FAIL"
                checks["cleanup_status"] = "CLEANUP_UNKNOWN"
                retained_object_key = key_ref
                if "CLEANUP_VERIFICATION_FAILED" not in error_categories:
                    error_categories.append("CLEANUP_VERIFICATION_FAILED")
                errors["cleanup_verification_error"] = _sanitize_error(exc, secrets)

    required_passes = (
        "endpoint_validation",
        "health_check",
        "upload",
        "exists",
        "download",
        "sha256_match",
        "delete",
        "verified_absence",
    )
    if all(checks[k] == "PASS" for k in required_passes) and checks["cleanup_status"] == "CLEANUP_VERIFIED":
        overall = "PASS"
        exit_code = 0
    elif checks["cleanup_status"] == "CLEANUP_UNKNOWN" or (
        "UPLOAD_OUTCOME_UNKNOWN" in error_categories and checks["cleanup_status"] != "CLEANUP_VERIFIED"
    ):
        overall = "UNKNOWN_OUTCOME"
        exit_code = 3
    else:
        overall = "FAIL"
        exit_code = 1

    result: dict[str, Any] = {
        "component": "object_storage",
        "provider": "supabase_s3",
        "bucket_name": bucket,
        "qualification_type": "external_live",
        "status": overall,
        "qualification_prefix": expected_prefix,
        "object_key": key_ref if (upload_confirmed or upload_attempted) else None,
        "retained_object_key": retained_object_key,
        "checks": checks,
        "error_categories": list(dict.fromkeys(error_categories)),
        "errors": errors,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return exit_code, result


def main() -> int:
    parser = argparse.ArgumentParser(description="Qualify real S3-compatible object storage safely.")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional path for machine-readable JSON report.")
    args = parser.parse_args()

    rc, result = run_object_storage_qualification()
    if result["status"] == "BLOCKED":
        print(result["reason"])
    else:
        print(
            f"{result['status']} — Object storage qualification "
            f"(cleanup={result['checks']['cleanup_status']})"
        )

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
