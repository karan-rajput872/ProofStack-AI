"use client";

import { useEffect, useState } from "react";
import { Check, Copy, ExternalLink, RefreshCw, ShieldAlert, ShieldCheck, Upload } from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import {
  getIrysFunding,
  getIrysStatus,
  listIrysRunRecords,
  previewIrysManifest,
  uploadIrysManifest,
  verifyIrysTransaction,
} from "@/lib/api";
import type {
  IrysArtifact,
  IrysEligibilityPreview,
  IrysFundingAssessment,
  IrysStatus,
} from "@/types/reproducibility";

export function IrysProvenancePanel({ runId }: { runId: string }) {
  const [statusInfo, setStatusInfo] = useState<IrysStatus | null>(null);
  const [fundingInfo, setFundingInfo] = useState<IrysFundingAssessment | null>(null);
  const [preview, setPreview] = useState<IrysEligibilityPreview | null>(null);
  const [records, setRecords] = useState<IrysArtifact[]>([]);
  const [approved, setApproved] = useState(false);
  const [copiedTx, setCopiedTx] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try {
      const [st, pv, recs] = await Promise.all([
        getIrysStatus(),
        previewIrysManifest(runId),
        listIrysRunRecords(runId),
      ]);
      setStatusInfo(st);
      setPreview((prev) => {
        if (prev && prev.content_hash !== pv.content_hash) {
          setApproved(false);
        }
        return pv;
      });
      setRecords(recs);
      try {
        const fund = await getIrysFunding(pv.content_size || 1024);
        setFundingInfo(fund);
      } catch {
        setFundingInfo(null);
      }
      setError(null);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load Irys provenance state.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        return refresh();
      }
    });
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  async function handleUpload() {
    if (!approved || !preview?.content_hash) return;
    setBusy(true);
    setError(null);
    try {
      await uploadIrysManifest(runId, {
        approved: true,
        approved_content_hash: preview.content_hash,
        allow_mock: false,
      });
      setApproved(false);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Irys upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(txRecordId: string) {
    setBusy(true);
    setError(null);
    try {
      await verifyIrysTransaction(txRecordId);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Verification check failed.");
    } finally {
      setBusy(false);
    }
  }

  function handleCopy(txId: string) {
    if (typeof navigator !== "undefined" && navigator.clipboard) {
      void navigator.clipboard.writeText(txId);
      setCopiedTx(txId);
      setTimeout(() => setCopiedTx(null), 2000);
    }
  }

  const canUploadReal = Boolean(statusInfo && statusInfo.status === "READY" && !statusInfo.is_mock);
  const matchingActiveRecord = preview
    ? records.find(
        (r) =>
          r.content_hash === preview.content_hash &&
          ["PENDING_UPLOAD", "UPLOADED", "VERIFIED", "UPLOAD_OUTCOME_UNKNOWN"].includes(r.upload_status),
      )
    : undefined;
  const hasUnknownOutcome = records.some(
    (r) =>
      r.upload_status === "UPLOAD_OUTCOME_UNKNOWN" ||
      r.transactions.some((tx) => tx.verification_result === "OUTCOME_UNKNOWN"),
  );

  return (
    <section
      aria-label="Irys Datachain Provenance"
      className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 space-y-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-sm font-medium text-zinc-100">
            Irys Datachain Provenance (Manifest Export)
          </h2>
          <p className="text-xs text-zinc-400">
            Distinct from Local Blackboard (agent coordination) and Supabase S3 (private documents).
          </p>
        </div>
        {statusInfo && (
          <StatusBadge
            label={`Irys: ${statusInfo.status}`}
            tone={
              statusInfo.status === "READY" && !statusInfo.is_mock
                ? "emerald"
                : statusInfo.status === "DISABLED" || statusInfo.status === "NOT_CONFIGURED"
                  ? "zinc"
                  : "amber"
            }
          />
        )}
      </div>

      {loading && (
        <p className="text-xs text-zinc-400" role="status">
          Loading Irys Datachain provenance status...
        </p>
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {hasUnknownOutcome && (
        <div role="alert" className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200 space-y-1">
          <p className="font-medium">Upload Outcome Unknown — Safe Recovery Required</p>
          <p className="text-[11px] text-amber-200/90">
            A previous upload timed out after submission. Do not blindly retry. Inspect your signer wallet history or gateway before re-submitting.
          </p>
        </div>
      )}

      {statusInfo && (
        <div className="grid gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 p-3 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <span className="text-zinc-500">Network / Mode:</span>{" "}
            <span className="font-mono text-zinc-200">
              {statusInfo.network} / {statusInfo.token} •{" "}
              {statusInfo.is_mock ? "MOCK_ONLY" : "DEVNET_LIVE"} •{" "}
              {statusInfo.mainnet_allowed ? "MAINNET_ALLOWED" : "MAINNET_BLOCKED"}
            </span>
          </div>
          <div>
            <span className="text-zinc-500">RPC / Signer:</span>{" "}
            <span className="text-zinc-200">
              {statusInfo.rpc_configured ? "RPC Configured" : "RPC Missing"} •{" "}
              {statusInfo.wallet_status ?? (statusInfo.wallet_configured ? "READY" : "BLOCKED_WALLET_NOT_CONFIGURED")}
            </span>
          </div>
          <div>
            <span className="text-zinc-500">Funding:</span>{" "}
            <span className="text-zinc-200">
              {fundingInfo?.funding_status ?? statusInfo.funding_status ?? "BLOCKED_WALLET_NOT_CONFIGURED"}
              {fundingInfo?.balance_atomic !== null && fundingInfo?.balance_atomic !== undefined
                ? ` • Bal ${fundingInfo.balance_atomic} wei`
                : ""}
              {fundingInfo?.price_atomic ? ` • Est. ${fundingInfo.price_atomic} wei` : ""}
              {fundingInfo?.funding_required_atomic && fundingInfo.funding_required_atomic !== "0"
                ? ` • Shortfall ${fundingInfo.funding_required_atomic} wei`
                : ""}
            </span>
          </div>
          <div>
            <span className="text-zinc-500">Status Detail:</span>{" "}
            <span className="text-zinc-300">{statusInfo.detail}</span>
          </div>
        </div>
      )}

      {preview && (
        <div className="space-y-3 rounded-lg border border-zinc-800 bg-zinc-950/50 p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium text-zinc-200">
              Sanitized Manifest Preview ({preview.artifact_type} v{preview.schema_version})
            </span>
            <span className="font-mono text-[11px] text-zinc-400">
              {preview.content_size} bytes • SHA-256: {preview.content_hash.slice(0, 16)}...
            </span>
          </div>

          <div className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
            <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>
              {preview.public_disclosure_warning} Live uploads require a registered (non-guest) account and may consume Devnet/Mainnet credits.
            </span>
          </div>

          <details className="rounded border border-zinc-800 bg-zinc-900/60 p-2">
            <summary className="cursor-pointer text-[11px] font-medium text-zinc-300">
              Inspect Exact Disclosed Manifest Fields
            </summary>
            <pre className="mt-2 max-h-48 overflow-auto font-mono text-[10px] text-zinc-300">
              {JSON.stringify(preview.manifest_preview, null, 2)}
            </pre>
          </details>

          <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
            <input
              type="checkbox"
              checked={approved}
              onChange={(e) => setApproved(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900"
            />
            <span>I explicitly approve publishing this sanitized manifest to Irys ({preview.network}).</span>
          </label>

          <button
            type="button"
            disabled={busy || !approved || !canUploadReal || Boolean(matchingActiveRecord)}
            onClick={() => void handleUpload()}
            className="inline-flex items-center gap-1.5 rounded-md bg-violet-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            {matchingActiveRecord
              ? `Recorded (${matchingActiveRecord.upload_status})`
              : canUploadReal
                ? "Upload Approved Manifest to Irys"
                : "Irys Signer Not Ready"}
          </button>
        </div>
      )}

      {!loading && records.length === 0 && (
        <p className="text-xs text-zinc-500">
          No Irys Datachain artifacts recorded for this research run yet.
        </p>
      )}

      {records.length > 0 && (
        <div className="space-y-2">
          <h3 className="text-xs font-medium text-zinc-300">Recorded Irys Artifacts ({records.length})</h3>
          {records.map((art) => (
            <div key={art.id} className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-[11px] text-zinc-300">
                  SHA-256: {art.content_hash.slice(0, 16)}... ({art.upload_status})
                </span>
                <StatusBadge
                  label={art.verification_status}
                  tone={
                    art.verification_status === "VERIFIED"
                      ? "emerald"
                      : art.verification_status === "MOCK_ONLY"
                        ? "amber"
                        : "zinc"
                  }
                />
              </div>
              {art.transactions.map((tx) => (
                <div key={tx.id} className="flex flex-wrap items-center justify-between gap-2 border-t border-zinc-800/80 pt-2">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-1.5 font-mono text-[11px] text-zinc-300">
                      <ShieldCheck className="h-3.5 w-3.5 text-zinc-400" />
                      <span>{tx.transaction_id ?? "No receipt"}</span>
                      {tx.is_mock && (
                        <span className="rounded bg-amber-500/20 px-1.5 py-0.5 text-[10px] text-amber-300">
                          MOCK ONLY
                        </span>
                      )}
                    </div>
                    {tx.failure_message && (
                      <p className="text-[11px] text-rose-300">{tx.failure_message}</p>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {tx.transaction_id && (
                      <button
                        type="button"
                        onClick={() => handleCopy(tx.transaction_id!)}
                        className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-800"
                      >
                        {copiedTx === tx.transaction_id ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                        Copy ID
                      </button>
                    )}
                    {tx.gateway_url && !tx.is_mock && (
                      <a
                        href={tx.gateway_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-800"
                      >
                        <ExternalLink className="h-3 w-3" /> Gateway
                      </a>
                    )}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleVerify(tx.id)}
                      className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
                    >
                      <RefreshCw className="h-3 w-3" /> {tx.is_mock ? "Verify Mock" : "Verify on Gateway"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
