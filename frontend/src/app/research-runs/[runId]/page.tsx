"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Download,
  FileText,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { AuthRequiredNotice } from "@/components/AuthRequiredNotice";
import { IrysProvenancePanel } from "@/components/IrysProvenancePanel";
import {
  ApiError,
  AUTH_CHANGE_EVENT,
  downloadReport,
  generateRunReport,
  getResearchRunManifest,
  listRunReports,
  reproduceResearchRun,
} from "@/lib/api";
import type {
  ReportFormat,
  ReportType,
  ResearchReport,
  ResearchRunManifestResponse,
} from "@/types/reproducibility";

const REPORT_TYPES: Array<{ value: ReportType; label: string }> = [
  { value: "executive_research_summary", label: "Executive Research Summary" },
  { value: "full_evidence_backed_report", label: "Full Evidence-Backed Report" },
  { value: "claim_verification_audit", label: "Claim Verification Audit" },
  { value: "contradiction_and_uncertainty_report", label: "Contradiction & Uncertainty Report" },
  { value: "source_provenance_and_verification_report", label: "Source Provenance & Verification Report" },
  { value: "research_run_comparison_report", label: "Research Run Comparison Report" },
  { value: "knowledge_graph_and_discovery_report", label: "Knowledge Graph & Discovery Report" },
];

export default function ResearchRunDetailPage() {
  const params = useParams<{ runId: string }>();
  const router = useRouter();
  const runId = params?.runId ?? "";

  const [manifest, setManifest] = useState<ResearchRunManifestResponse | null>(null);
  const [reports, setReports] = useState<ResearchReport[]>([]);
  const [reportType, setReportType] = useState<ReportType>("full_evidence_backed_report");
  const [reportFormat, setReportFormat] = useState<ReportFormat>("markdown");
  const [busy, setBusy] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadRun() {
    if (!runId) return;
    try {
      const [m, reps] = await Promise.all([
        getResearchRunManifest(runId),
        listRunReports(runId),
      ]);
      setManifest(m);
      setReports(reps);
      setAuthRequired(false);
      setError(null);
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthRequired(true);
        setError(null);
      } else {
        setError(err instanceof Error ? err.message : "Failed to load research run.");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    const triggerLoad = () => {
      void Promise.resolve().then(() => {
        if (active) return loadRun();
      });
    };
    triggerLoad();
    window.addEventListener(AUTH_CHANGE_EVENT, triggerLoad);
    return () => {
      active = false;
      window.removeEventListener(AUTH_CHANGE_EVENT, triggerLoad);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId]);

  async function handleReproduce() {
    if (!manifest) return;
    setBusy(true);
    setError(null);
    try {
      const newRun = await reproduceResearchRun(manifest.run.id);
      router.push(`/research-runs/${newRun.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to reproduce run.");
    } finally {
      setBusy(false);
    }
  }

  async function handleGenerateReport() {
    if (!manifest) return;
    setBusy(true);
    setError(null);
    try {
      await generateRunReport(manifest.run.id, {
        report_type: reportType,
        report_format: reportFormat,
      });
      await loadRun();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate report.");
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-6 text-sm text-zinc-400">
        Loading research run manifest...
      </div>
    );
  }

  if (authRequired) {
    return (
      <div className="space-y-4">
        <AuthRequiredNotice />
      </div>
    );
  }

  if (!manifest) {
    return (
      <div className="space-y-4">
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error ?? "Research run not found."}
        </div>
        <Link
          href="/research"
          className="inline-flex items-center gap-2 text-xs text-zinc-300 hover:text-zinc-100"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Research Workspace
        </Link>
      </div>
    );
  }

  const { run } = manifest;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-800/80 pb-5 sm:flex-row sm:items-center">
        <div>
          <Link
            href={`/research?sessionId=${run.research_session_id}`}
            className="inline-flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Session
          </Link>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight text-zinc-50">
            Research Run #{run.run_number}
          </h1>
          <p className="mt-1 font-mono text-xs text-zinc-400">{run.id}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusBadge
            label={run.status}
            tone={run.status === "completed" ? "emerald" : run.status === "failed" ? "rose" : "amber"}
          />
          <StatusBadge
            label={run.reproducibility_status}
            tone={manifest.exact_reproduction_possible ? "emerald" : "amber"}
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleReproduce()}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-medium text-zinc-950 hover:bg-emerald-400 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Reproduce Run
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-medium text-zinc-100">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            Reproducibility Manifest
          </div>
          <p className="text-xs text-zinc-400">
            Mode: <span className="text-zinc-200">{run.execution_mode}</span> | Schema:{" "}
            <span className="text-zinc-200">v{run.schema_version}</span> | Duration:{" "}
            <span className="text-zinc-200">{run.duration_ms ?? 0} ms</span>
          </p>
          {run.reproduced_from_run_id && (
            <p className="text-xs text-zinc-400">
              Reproduced from:{" "}
              <Link
                href={`/research-runs/${run.reproduced_from_run_id}`}
                className="font-mono text-emerald-400 hover:underline"
              >
                {run.reproduced_from_run_id}
              </Link>
            </p>
          )}
          <div className="space-y-1">
            {manifest.reproducibility_notes.map((n, i) => (
              <p key={i} className="text-xs text-zinc-300">
                • {n}
              </p>
            ))}
            {manifest.caveats.map((c, i) => (
              <p key={i} className="text-xs text-amber-300">
                ⚠ {c}
              </p>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-medium text-zinc-100">
            <FileText className="h-4 w-4 text-sky-400" />
            Report Generation & Export
          </div>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Report type"
              value={reportType}
              onChange={(e) => setReportType(e.target.value as ReportType)}
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
            >
              {REPORT_TYPES.map((rt) => (
                <option key={rt.value} value={rt.value}>
                  {rt.label}
                </option>
              ))}
            </select>
            <select
              aria-label="Report format"
              value={reportFormat}
              onChange={(e) => setReportFormat(e.target.value as ReportFormat)}
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-100"
            >
              <option value="markdown">Markdown (.md)</option>
              <option value="pdf">PDF (.pdf)</option>
              <option value="docx">Word (.docx)</option>
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleGenerateReport()}
              className="rounded-lg bg-zinc-100 px-3 py-1.5 text-xs font-medium text-zinc-950 hover:bg-white disabled:opacity-50"
            >
              Generate Report
            </button>
          </div>

          <div className="space-y-2 pt-2">
            {reports.length === 0 ? (
              <p className="text-xs text-zinc-500">No reports generated for this run yet.</p>
            ) : (
              reports.map((rep) => (
                <div
                  key={rep.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-xs"
                >
                  <div>
                    <p className="font-medium text-zinc-200">{rep.title}</p>
                    <p className="text-[11px] text-zinc-400">
                      {rep.filename} • {rep.file_size_bytes ?? 0} bytes • SHA-256{" "}
                      {rep.content_hash ? `${rep.content_hash.slice(0, 12)}...` : "n/a"}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      void downloadReport(rep.id, rep.filename).catch((e: unknown) =>
                        setError(e instanceof Error ? e.message : "Download failed."),
                      )
                    }
                    className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-800"
                  >
                    <Download className="h-3 w-3" /> Download
                  </button>
                </div>
              ))
            )}
          </div>
        </section>
      </div>

      <section className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 space-y-3">
        <h2 className="text-sm font-medium text-zinc-100">
          Recorded Source Manifest ({run.source_manifest.length})
        </h2>
        {run.source_manifest.length === 0 ? (
          <p className="text-xs text-zinc-500">No sources were attached when this run started.</p>
        ) : (
          <div className="space-y-2">
            {run.source_manifest.map((src, idx) => (
              <div
                key={idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2 text-xs"
              >
                <span className="font-medium text-zinc-200">
                  {String(src.filename ?? src.source_id ?? "Source")}
                </span>
                <span className="font-mono text-[11px] text-zinc-400">
                  SHA-256: {String(src.sha256_checksum ?? "").slice(0, 16)}...
                </span>
              </div>
            ))}
          </div>
        )}
      </section>

      <IrysProvenancePanel runId={run.id} />
    </div>
  );
}
