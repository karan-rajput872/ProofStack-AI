"""S3 / Supabase object storage external qualification runner (Workstream C).

Requires all four configuration values:
  - S3_BUCKET_NAME
  - S3_ENDPOINT_URL (validated HTTPS URL with host; never falls back to AWS S3)
  - S3_ACCESS_KEY_ID
  - S3_SECRET_ACCESS_KEY
S3_REGION defaults to 'auto'. Never prints credentials or secrets.

Returns exit code:
  0 = PASS (all checks + verified cleanup)
  1 = FAIL
  2 = BLOCKED (credentials or endpoint not configured)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable
from urllib.parse import urlparse
import uuid

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


def validate_https_endpoint(endpoint_url: str | None) -> tuple[bool, str]:
    """Validate that endpoint_url is a well-formed HTTPS URL with a host."""
    if not endpoint_url or not endpoint_url.strip():
        return False, "Endpoint URL is empty."
    cleaned = endpoint_url.strip()
    if any(ch.isspace() for ch in cleaned):
        return False, "Endpoint URL contains whitespace."
    parsed = urlparse(cleaned)
    if parsed.scheme.lower() != "https":
        return False, "Endpoint URL must use https://."
    if not parsed.hostname:
        return False, "Endpoint URL must include a valid host."
    return True, "Valid HTTPS endpoint."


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

    ep_ok, ep_reason = validate_https_endpoint(endpoint)
    if not ep_ok:
        checks["endpoint_validation"] = "FAIL"
        return 1, {
            "component": "object_storage",
            "status": "FAIL",
            "error": ep_reason,
            "checks": checks,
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
    payload = f"proofstack-s3-qual-{run_id}".encode("utf-8")
    expected_sha = hashlib.sha256(payload).hexdigest()

    key_ref: str | None = None
    retained_object_key: str | None = None
    errors: dict[str, str] = {}

    try:
        hc_ok = bool(backend.health_check())
        checks["health_check"] = "PASS" if hc_ok else "FAIL"
        if not hc_ok:
            raise RuntimeError("Bucket health_check returned False.")

        meta = backend.save(qual_session, ".txt", payload)
        key_ref = meta.storage_reference
        if not key_ref.startswith(expected_prefix):
            checks["upload"] = "FAIL"
            raise RuntimeError("Uploaded key did not match qualification prefix.")
        checks["upload"] = "PASS"

        exists_ok = bool(backend.exists(key_ref))
        checks["exists"] = "PASS" if exists_ok else "FAIL"
        if not exists_ok:
            raise RuntimeError("Uploaded qualification object not found via exists().")

        got = backend.retrieve(key_ref)
        checks["download"] = "PASS"
        sha_ok = hashlib.sha256(got).hexdigest() == expected_sha
        checks["sha256_match"] = "PASS" if sha_ok else "FAIL"
        if not sha_ok:
            raise RuntimeError("Downloaded payload SHA-256 mismatch.")
    except Exception as exc:
        errors["qualification_error"] = f"{type(exc).__name__}: {exc}"
        for k in ("health_check", "upload", "exists", "download", "sha256_match"):
            if checks[k] == "NOT_RUN":
                checks[k] = "FAIL" if k == "upload" and key_ref is None else "SKIPPED"
    finally:
        if key_ref is not None:
            try:
                deleted = bool(backend.delete(key_ref))
                checks["delete"] = "PASS" if deleted else "FAIL"
            except Exception as exc:
                checks["delete"] = "FAIL"
                errors["delete_error"] = f"{type(exc).__name__}: {exc}"

            try:
                still_exists = bool(backend.exists(key_ref))
                if not still_exists and checks["delete"] == "PASS":
                    checks["verified_absence"] = "PASS"
                    checks["cleanup_status"] = "CLEANUP_VERIFIED"
                else:
                    checks["verified_absence"] = "FAIL"
                    checks["cleanup_status"] = "CLEANUP_FAILED"
                    retained_object_key = key_ref
            except Exception as exc:
                checks["verified_absence"] = "FAIL"
                checks["cleanup_status"] = "CLEANUP_FAILED"
                retained_object_key = key_ref
                errors["cleanup_verification_error"] = f"{type(exc).__name__}: {exc}"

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
    overall = (
        "PASS"
        if all(checks[k] == "PASS" for k in required_passes)
        and checks["cleanup_status"] == "CLEANUP_VERIFIED"
        else "FAIL"
    )

    result: dict[str, Any] = {
        "component": "object_storage",
        "status": overall,
        "qualification_prefix": expected_prefix,
        "object_key": key_ref,
        "retained_object_key": retained_object_key,
        "checks": checks,
        "errors": errors,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return (0 if overall == "PASS" else 1), result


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
