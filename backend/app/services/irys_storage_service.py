"""Service layer for sanitized manifest generation, privacy gating, and Irys Datachain uploads."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import Principal
from app.integrations.irys_sdk_adapter import (
    IrysSdkProtocol,
    IrysUploadError,
    build_irys_sdk_adapter,
)
from app.models.irys import IrysArtifact, IrysTransaction
from app.models.reproducibility import ResearchRun
from app.models.research import (
    AgentExecution,
    ContradictionRecord,
    EvidenceRecord,
    ResearchClaim,
    ResearchGap,
    ResearchSession,
    ResearchSource,
)
from app.schemas.irys import (
    IrysArtifactView,
    IrysEligibilityPreviewResponse,
    IrysFundingAssessmentView,
    IrysStatusResponse,
    IrysTransactionView,
)

ALLOWED_MANIFEST_MIME = "application/json"


_HEX_KEY_RE = re.compile(r"0x[a-fA-F0-9]{64}")


def canonical_manifest_bytes(manifest: dict[str, Any]) -> bytes:
    """Deterministic canonical UTF-8 JSON bytes for hashing and Irys upload."""
    serialized = json.dumps(manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return serialized.encode("utf-8")


def stable_idempotency_key(
    workspace_id: str, run_id: str, content_hash: str, network: str, artifact_type: str
) -> str:
    """Deterministic application-level idempotency key without timestamps."""
    raw = f"{workspace_id}:{run_id}:{content_hash}:{network}:{artifact_type}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class IrysStorageService:
    """Coordinates sanitized manifest creation, explicit approval, upload, and read-back."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        *,
        adapter: IrysSdkProtocol | None = None,
    ) -> None:
        self._db = db
        self._settings = settings
        self._adapter = adapter

    def _sanitize_failure(self, message: str) -> str:
        cleaned = (message or "Irys operation failed.").strip()
        for secret in (
            self._settings.irys_signer_private_key,
            self._settings.irys_rpc_url,
            self._settings.database_url,
            self._settings.auth_secret_key,
            self._settings.gemini_api_key,
            self._settings.openai_api_key,
            self._settings.anthropic_api_key,
            self._settings.s3_secret_access_key,
        ):
            if secret and secret.strip():
                cleaned = cleaned.replace(secret.strip(), "[REDACTED]")
        cleaned = _HEX_KEY_RE.sub("[REDACTED_HEX_KEY]", cleaned)
        return cleaned[:240]

    def _sanitize_receipt(self, receipt: dict[str, Any]) -> dict[str, Any]:
        allowed_keys = ("id", "timestamp", "network", "token", "address", "bytes_uploaded", "mode")
        return {k: receipt[k] for k in allowed_keys if k in receipt}

    def _enforce_disclosure_auth(self, principal: Principal, *, allow_mock: bool) -> None:
        if allow_mock:
            if self._settings.app_env == "production" and not self._settings.irys_use_mock:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Mock Irys uploads are disabled in production.",
                )
            return
        if not principal.user_id or principal.is_guest or principal.auth_method != "jwt_user":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Registered non-guest user authorization is required for public Irys Datachain uploads.",
            )

    def _get_adapter(self, *, allow_mock: bool = False) -> IrysSdkProtocol:
        if self._adapter is not None:
            return self._adapter
        return build_irys_sdk_adapter(self._settings, allow_mock=allow_mock)

    def _get_run_and_session(self, workspace_id: str, run_id: str) -> tuple[ResearchRun, ResearchSession]:
        run = self._db.scalar(
            select(ResearchRun).where(
                ResearchRun.id == run_id,
                ResearchRun.workspace_id == workspace_id,
            )
        )
        if run is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research run not found.")
        sess = self._db.scalar(
            select(ResearchSession).where(
                ResearchSession.id == run.research_session_id,
                ResearchSession.workspace_id == workspace_id,
            )
        )
        if sess is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research session not found.")
        return run, sess

    def get_status(self, *, allow_mock: bool = False) -> IrysStatusResponse:
        r = self._get_adapter(allow_mock=allow_mock).readiness()
        return IrysStatusResponse(
            enabled=r.enabled,
            configured=r.configured,
            sdk_available=r.sdk_available,
            wallet_configured=r.wallet_configured,
            rpc_configured=r.rpc_configured,
            wallet_status=r.wallet_status,
            funding_status=r.funding_status,
            network=r.network,
            token=r.token,
            gateway_url=r.gateway_url,
            mainnet_allowed=r.mainnet_allowed,
            is_mock=r.is_mock,
            status=r.status,
            detail=r.detail,
        )

    def prepare_upload(self, workspace_id: str, run_id: str) -> dict[str, Any]:
        """PREPARE_ONLY stage: serialize sanitized manifest, compute hash & idempotency key without uploading."""
        preview = self.preview_artifact(workspace_id, run_id)
        readiness = self._get_adapter(allow_mock=False).readiness()
        idempotency_key = stable_idempotency_key(
            workspace_id, run_id, preview.content_hash, readiness.network, preview.artifact_type
        )
        return {
            "stage": "PREPARE_ONLY",
            "research_run_id": run_id,
            "content_hash": preview.content_hash,
            "content_size": preview.content_size,
            "idempotency_key": idempotency_key,
            "upload_readiness": readiness.status,
            "wallet_status": readiness.wallet_status,
            "funding_status": readiness.funding_status,
            "transaction_submitted": False,
        }

    def assess_funding(self, payload_bytes: int = 1024, *, allow_mock: bool = False) -> IrysFundingAssessmentView:
        """READ_ONLY_VERIFY stage: assess Irys Devnet upload price & balance without submitting."""
        res = self._get_adapter(allow_mock=allow_mock).assess_funding(payload_bytes=payload_bytes)
        return IrysFundingAssessmentView(
            network=res.network,
            token=res.token,
            bundler_url=res.bundler_url,
            payload_bytes=res.payload_bytes,
            price_atomic=res.price_atomic,
            balance_atomic=res.balance_atomic,
            sufficient=res.sufficient,
            funding_required_atomic=res.funding_required_atomic,
            funding_status=res.funding_status,
            wallet_configured=res.wallet_configured,
            address=res.address,
            detail=self._sanitize_failure(res.detail),
            transaction_submitted=False,
        )

    def build_sanitized_manifest(self, workspace_id: str, run_id: str) -> tuple[dict[str, Any], bytes, str]:
        run, sess = self._get_run_and_session(workspace_id, run_id)

        agents = []
        if run.execution_id:
            agent_rows = self._db.scalars(
                select(AgentExecution).where(AgentExecution.execution_id == run.execution_id)
            ).all()
            agents = [
                {"agent_type": a.agent_type, "status": a.status}
                for a in sorted(agent_rows, key=lambda x: x.agent_type)
            ]

        evidence_count = int(
            self._db.scalar(
                select(func.count()).select_from(EvidenceRecord).where(EvidenceRecord.session_id == sess.id)
            )
            or 0
        )
        claim_count = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchClaim).where(ResearchClaim.session_id == sess.id)
            )
            or 0
        )
        contradiction_count = int(
            self._db.scalar(
                select(func.count()).select_from(ContradictionRecord).where(ContradictionRecord.session_id == sess.id)
            )
            or 0
        )
        gap_count = int(
            self._db.scalar(
                select(func.count()).select_from(ResearchGap).where(ResearchGap.session_id == sess.id)
            )
            or 0
        )
        sources = self._db.scalars(
            select(ResearchSource).where(ResearchSource.session_id == sess.id)
        ).all()

        # Strictly sanitized: no task titles, no filenames, no raw document text, no secrets
        manifest = {
            "application": "ProofStack-AI",
            "schema_version": "2.0",
            "artifact_type": "research_execution_manifest",
            "research_run_id": run.id,
            "run_number": run.run_number,
            "execution_mode": run.execution_mode,
            "created_at_utc": (
                run.created_at.astimezone(timezone.utc).isoformat()
                if run.created_at.tzinfo
                else run.created_at.replace(tzinfo=timezone.utc).isoformat()
            ),
            "agents": agents,
            "counts": {
                "evidence": evidence_count,
                "claims": claim_count,
                "contradictions": contradiction_count,
                "research_gaps": gap_count,
                "sources": len(sources),
            },
            "source_hashes": sorted([s.sha256_checksum for s in sources]),
            "persistence_layer": "irys_manifest_export",
        }
        raw_bytes = canonical_manifest_bytes(manifest)
        content_hash = hashlib.sha256(raw_bytes).hexdigest()
        return manifest, raw_bytes, content_hash

    def preview_artifact(self, workspace_id: str, run_id: str) -> IrysEligibilityPreviewResponse:
        manifest, raw_bytes, content_hash = self.build_sanitized_manifest(workspace_id, run_id)
        st = self.get_status()
        return IrysEligibilityPreviewResponse(
            research_run_id=run_id,
            artifact_type="research_execution_manifest",
            schema_version="2.0",
            mime_type=ALLOWED_MANIFEST_MIME,
            content_size=len(raw_bytes),
            content_hash=content_hash,
            sanitization_status="sanitized",
            public_disclosure_warning=(
                "Approved Irys uploads become publicly retrievable via the Irys gateway. "
                "Task titles, filenames, raw source files, and secrets are excluded."
            ),
            network=st.network,
            irys_status=st.status,
            manifest_preview=manifest,
        )

    def _to_artifact_view(self, artifact: IrysArtifact) -> IrysArtifactView:
        txs = self._db.scalars(
            select(IrysTransaction)
            .where(IrysTransaction.artifact_id == artifact.id)
            .order_by(IrysTransaction.created_at.desc())
        ).all()
        return IrysArtifactView(
            id=artifact.id,
            research_run_id=artifact.research_run_id,
            artifact_type=artifact.artifact_type,
            schema_version=artifact.schema_version,
            content_hash=artifact.content_hash,
            content_size=artifact.content_size,
            mime_type=artifact.mime_type,
            sanitization_status=artifact.sanitization_status,
            upload_status=artifact.upload_status,
            verification_status=artifact.verification_status,
            approved_by=artifact.approved_by,
            approved_at=artifact.approved_at,
            created_at=artifact.created_at,
            transactions=[
                IrysTransactionView(
                    id=t.id,
                    artifact_id=t.artifact_id,
                    network=t.network,
                    token=t.token,
                    transaction_id=t.transaction_id,
                    uploader_address=t.uploader_address,
                    gateway_url=t.gateway_url,
                    is_mock=t.is_mock,
                    readback_at=t.readback_at,
                    verified_hash=t.verified_hash,
                    verification_result=t.verification_result,
                    failure_code=t.failure_code,
                    failure_message=t.failure_message,
                    created_at=t.created_at,
                )
                for t in txs
            ],
        )

    def list_run_records(self, workspace_id: str, run_id: str) -> list[IrysArtifactView]:
        self._get_run_and_session(workspace_id, run_id)
        artifacts = self._db.scalars(
            select(IrysArtifact)
            .where(
                IrysArtifact.workspace_id == workspace_id,
                IrysArtifact.research_run_id == run_id,
            )
            .order_by(IrysArtifact.created_at.desc())
        ).all()
        return [self._to_artifact_view(a) for a in artifacts]

    def upload_approved_manifest(
        self,
        principal: Principal,
        run_id: str,
        *,
        approved: bool,
        approved_content_hash: str | None = None,
        allow_mock: bool = False,
    ) -> IrysArtifactView:
        self._enforce_disclosure_auth(principal, allow_mock=allow_mock)
        if not approved:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Explicit user approval (approved=true) is required before Irys upload.",
            )

        workspace_id = principal.workspace_id
        user_id = principal.user_id or f"mock:{principal.workspace_id}"
        _, _ = self._get_run_and_session(workspace_id, run_id)
        manifest, raw_bytes, content_hash = self.build_sanitized_manifest(workspace_id, run_id)

        norm_approved_hash = (approved_content_hash or "").strip().lower()
        if not allow_mock:
            if not re.match(r"^[0-9a-f]{64}$", norm_approved_hash):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="approved_content_hash must be a valid 64-character hexadecimal SHA-256 digest.",
                )
        if norm_approved_hash and norm_approved_hash != content_hash.lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Manifest content changed after approval; renewed approval is required.",
            )

        if len(raw_bytes) > self._settings.irys_upload_max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Sanitized manifest exceeds IRYS_UPLOAD_MAX_BYTES.",
            )

        adapter = self._get_adapter(allow_mock=allow_mock)
        readiness = adapter.readiness()
        if readiness.status != "READY":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Irys upload blocked ({readiness.status}): {readiness.detail}",
            )

        # Idempotency: reuse existing artifact for (run_id, content_hash)
        artifact = self._db.scalar(
            select(IrysArtifact).where(
                IrysArtifact.workspace_id == workspace_id,
                IrysArtifact.research_run_id == run_id,
                IrysArtifact.content_hash == content_hash,
            )
        )
        now = datetime.now(timezone.utc)
        if artifact is None:
            artifact = IrysArtifact(
                workspace_id=workspace_id,
                research_run_id=run_id,
                artifact_type="research_execution_manifest",
                schema_version="2.0",
                content_hash=content_hash,
                content_size=len(raw_bytes),
                mime_type=ALLOWED_MANIFEST_MIME,
                sanitization_status="sanitized",
                upload_status="PENDING_UPLOAD",
                verification_status="NOT_VERIFIED",
                approved_by=user_id,
                approved_at=now,
                approved_content_hash=content_hash,
                disclosure_network=readiness.network,
            )
            self._db.add(artifact)
            self._db.commit()
            self._db.refresh(artifact)
        elif artifact.upload_status in ("PENDING_UPLOAD", "UPLOADED", "VERIFIED", "UPLOAD_OUTCOME_UNKNOWN"):
            return self._to_artifact_view(artifact)

        idempotency_key = stable_idempotency_key(
            workspace_id, run_id, content_hash, readiness.network, "research_execution_manifest"
        )
        existing_tx = self._db.scalar(
            select(IrysTransaction).where(IrysTransaction.idempotency_key == idempotency_key)
        )
        if existing_tx is not None:
            return self._to_artifact_view(artifact)

        tags = [
            {"name": "App-Name", "value": "ProofStack-AI"},
            {"name": "Artifact-Type", "value": "research_execution_manifest"},
            {"name": "Schema-Version", "value": "2.0"},
            {"name": "Research-Run-ID", "value": run_id},
            {"name": "Content-SHA256", "value": content_hash},
            {"name": "Content-Type", "value": ALLOWED_MANIFEST_MIME},
            {"name": "Environment", "value": self._settings.app_env},
        ]

        try:
            receipt = adapter.upload(raw_bytes, tags, idempotency_key=idempotency_key)
        except IrysUploadError as exc:
            is_ambiguous = exc.code == "upload_outcome_unknown"
            safe_err = self._sanitize_failure(str(exc))
            artifact.upload_status = "UPLOAD_OUTCOME_UNKNOWN" if is_ambiguous else "FAILED"
            tx = IrysTransaction(
                workspace_id=workspace_id,
                artifact_id=artifact.id,
                network=readiness.network,
                token=readiness.token,
                is_mock=readiness.is_mock,
                verification_result="OUTCOME_UNKNOWN" if is_ambiguous else "FAILED",
                failure_code=exc.code[:64],
                failure_message=safe_err,
                idempotency_key=idempotency_key,
            )
            self._db.add(tx)
            self._db.commit()
            http_code = status.HTTP_504_GATEWAY_TIMEOUT if is_ambiguous else status.HTTP_502_BAD_GATEWAY
            raise HTTPException(status_code=http_code, detail=safe_err) from exc

        artifact.upload_status = "UPLOADED"
        tx = IrysTransaction(
            workspace_id=workspace_id,
            artifact_id=artifact.id,
            network=receipt.network,
            token=receipt.token,
            transaction_id=receipt.transaction_id,
            uploader_address=receipt.uploader_address,
            gateway_url=receipt.gateway_url,
            is_mock=receipt.is_mock,
            receipt_metadata=self._sanitize_receipt(receipt.raw_receipt),
            verification_result="PENDING",
            idempotency_key=idempotency_key,
        )
        self._db.add(tx)
        self._db.commit()
        self._db.refresh(tx)

        if self._settings.irys_verify_readback:
            self._verify_tx_record(adapter, artifact, tx)

        return self._to_artifact_view(artifact)

    def _verify_tx_record(
        self, adapter: IrysSdkProtocol, artifact: IrysArtifact, tx: IrysTransaction
    ) -> None:
        if not tx.transaction_id:
            return
        res = adapter.verify_gateway(tx.transaction_id, artifact.content_hash)
        tx.readback_at = datetime.now(timezone.utc)
        tx.verified_hash = res.retrieved_hash
        tx.verification_result = res.status
        if res.status == "VERIFIED" and not tx.is_mock:
            artifact.verification_status = "VERIFIED"
        elif res.status == "MOCK_ONLY" or tx.is_mock:
            artifact.verification_status = "MOCK_ONLY"
        else:
            artifact.verification_status = res.status
            tx.failure_code = res.status.lower()
            tx.failure_message = res.detail
        self._db.commit()

    def verify_transaction(
        self, workspace_id: str, tx_record_id: str, *, allow_mock: bool = False
    ) -> IrysArtifactView:
        tx = self._db.scalar(
            select(IrysTransaction).where(
                IrysTransaction.id == tx_record_id,
                IrysTransaction.workspace_id == workspace_id,
            )
        )
        if tx is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Irys transaction not found.")
        artifact = self._db.scalar(
            select(IrysArtifact).where(
                IrysArtifact.id == tx.artifact_id,
                IrysArtifact.workspace_id == workspace_id,
            )
        )
        if artifact is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Irys artifact not found.")
        adapter = self._get_adapter(allow_mock=(allow_mock or tx.is_mock))
        self._verify_tx_record(adapter, artifact, tx)
        return self._to_artifact_view(artifact)
