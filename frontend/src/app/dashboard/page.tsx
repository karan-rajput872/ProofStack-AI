"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Archive,
  ArrowUpRight,
  FolderKanban,
  Plus,
  ServerCrash,
} from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { AuthRequiredNotice } from "@/components/AuthRequiredNotice";
import {
  ApiError,
  archiveSession,
  AUTH_CHANGE_EVENT,
  fetchSystemStatus,
  getApiBaseUrl,
  getWorkspaceIntelligenceDashboard,
  listSessions,
  listWorkspaceRuns,
} from "@/lib/api";
import type { WorkspaceIntelligenceDashboardView } from "@/types/intelligence";
import type { ResearchRun } from "@/types/reproducibility";
import type { ResearchSession } from "@/types/research";
import type { SystemStatusResponse } from "@/types/system";

function statusTone(status: string): "emerald" | "amber" | "zinc" | "rose" {
  if (status === "completed") return "emerald";
  if (status === "partially_completed" || status === "running" || status === "queued")
    return "amber";
  if (status === "failed") return "rose";
  return "zinc";
}

export default function DashboardPage() {
  const [status, setStatus] = useState<SystemStatusResponse | null>(null);
  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [intel, setIntel] = useState<WorkspaceIntelligenceDashboardView | null>(
    null,
  );
  const [recentRuns, setRecentRuns] = useState<ResearchRun[]>([]);
  const [totalSessions, setTotalSessions] = useState(0);
  const [authRequired, setAuthRequired] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function loadDashboard(signal?: AbortSignal) {
    try {
      const sysData = await fetchSystemStatus(signal);
      setStatus(sysData);
      try {
        const [sessData, intelData, runsData] = await Promise.all([
          listSessions(20, 0),
          getWorkspaceIntelligenceDashboard(signal).catch(() => null),
          listWorkspaceRuns(5, signal).catch(() => []),
        ]);
        setSessions(sessData.items);
        setIntel(intelData);
        setRecentRuns(runsData);
        setTotalSessions(sessData.total);
        setAuthRequired(false);
      } catch (authErr: unknown) {
        if (authErr instanceof ApiError && authErr.status === 401) {
          setSessions([]);
          setIntel(null);
          setRecentRuns([]);
          setTotalSessions(0);
          setAuthRequired(true);
        } else {
          throw authErr;
        }
      }
      setError(null);
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError(
        err instanceof Error ? err.message : "Unable to reach backend API.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const controller = new AbortController();
    const triggerLoad = () => {
      void Promise.resolve().then(() => {
        if (!controller.signal.aborted) {
          return loadDashboard(controller.signal);
        }
      });
    };
    triggerLoad();
    window.addEventListener(AUTH_CHANGE_EVENT, triggerLoad);
    return () => {
      controller.abort();
      window.removeEventListener(AUTH_CHANGE_EVENT, triggerLoad);
    };
  }, []);

  async function handleArchive(sessionId: string) {
    try {
      await archiveSession(sessionId);
      await loadDashboard();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to archive session.");
    }
  }

  const activeCount = sessions.filter((s) =>
    ["queued", "initializing", "running"].includes(s.status),
  ).length;
  const completedCount = sessions.filter((s) => s.status === "completed").length;
  const partialCount = sessions.filter(
    (s) => s.status === "partially_completed",
  ).length;

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-4 border-b border-zinc-800/80 pb-6 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">
            Workspace Dashboard
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Persistent research sessions, execution metrics, and live
            integration readiness.
          </p>
        </div>

        <Link
          href="/research"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-violet-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-violet-500"
        >
          <Plus className="h-4 w-4" />
          New Research Session
        </Link>
      </div>

      {!loading && authRequired && <AuthRequiredNotice />}

      {!loading && !error && !authRequired && (
        <section
          aria-label="Session Metrics"
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <span className="text-xs font-medium text-zinc-400">
              Total Sessions
            </span>
            <p className="mt-2 text-2xl font-semibold text-zinc-100">
              {totalSessions}
            </p>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <span className="text-xs font-medium text-zinc-400">
              Active Executions
            </span>
            <p className="mt-2 text-2xl font-semibold text-zinc-100">
              {activeCount}
            </p>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <span className="text-xs font-medium text-zinc-400">Completed</span>
            <p className="mt-2 text-2xl font-semibold text-emerald-300">
              {completedCount}
            </p>
          </div>
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
            <span className="text-xs font-medium text-zinc-400">
              Partially Completed
            </span>
            <p className="mt-2 text-2xl font-semibold text-amber-300">
              {partialCount}
            </p>
          </div>
        </section>
      )}

      {!loading && !error && !authRequired && intel && (
        <section
          aria-label="Workspace Intelligence Metrics"
          className="space-y-3"
        >
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-400">
              Research Intelligence Overview
            </h2>
            <Link
              href="/knowledge-graph"
              className="text-xs font-medium text-violet-400 hover:text-violet-300"
            >
              Open Knowledge Graph →
            </Link>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <span className="text-xs text-zinc-400">Knowledge Graph</span>
              <p className="mt-1.5 text-lg font-semibold text-zinc-100">
                {intel.kg_nodes} Nodes • {intel.kg_edges} Edges
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-500">
                Pending reviews: {intel.pending_relationship_candidates}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <span className="text-xs text-zinc-400">Claim Intelligence</span>
              <p className="mt-1.5 text-lg font-semibold text-zinc-100">
                {intel.total_claims} Claims ({intel.supported_claims} supported)
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-500">
                Contested/Contradicted:{" "}
                {intel.contested_claims + intel.contradicted_claims}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <span className="text-xs text-zinc-400">
                Evidence &amp; Conflicts
              </span>
              <p className="mt-1.5 text-lg font-semibold text-zinc-100">
                {intel.total_evidence} Evidence • {intel.detected_contradictions}{" "}
                Conflicts
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-500">
                Sources: {intel.total_sources}
              </p>
            </div>
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <span className="text-xs text-zinc-400">
                Topics &amp; Discovery
              </span>
              <p className="mt-1.5 text-lg font-semibold text-zinc-100">
                {intel.identified_topics} Topics • {intel.open_research_gaps}{" "}
                Open Gaps
              </p>
              <p className="mt-0.5 text-[11px] text-zinc-500">
                Active recommendations: {intel.active_recommendations}
              </p>
            </div>
          </div>
        </section>
      )}

      <section aria-labelledby="system-integration-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2
            id="system-integration-heading"
            className="text-sm font-semibold uppercase tracking-wider text-zinc-400"
          >
            System Integration Status
          </h2>
          <span className="text-xs text-zinc-500">API: {getApiBaseUrl()}</span>
        </div>

        {loading && (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-5 text-sm text-zinc-400">
            Probing backend status...
          </div>
        )}

        {!loading && error && (
          <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/5 p-5">
            <ServerCrash className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" />
            <div className="space-y-1">
              <p className="text-sm font-medium text-amber-200">
                Backend API unreachable
              </p>
              <p className="text-xs text-zinc-400">
                {error} Start the FastAPI server to inspect live configuration
                and persisted sessions.
              </p>
            </div>
          </div>
        )}

        {!loading && status && (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-400">
                  Backend API
                </span>
                <StatusBadge label={status.service.status} tone="emerald" />
              </div>
              <p className="mt-2 text-sm font-medium text-zinc-100">
                Mode: {status.service.execution_mode}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                Version {status.service.version}
              </p>
            </div>

            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-400">
                  Database
                </span>
                <StatusBadge
                  label={
                    status.integrations.database.operational
                      ? "operational"
                      : status.integrations.database.configured
                        ? "configured"
                        : "sqlite-dev"
                  }
                  tone={
                    status.integrations.database.operational
                      ? "emerald"
                      : status.integrations.database.configured
                        ? "amber"
                        : "zinc"
                  }
                />
              </div>
              <p className="mt-2 text-sm font-medium text-zinc-100">
                {status.integrations.database.engine}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                {status.integrations.database.detail}
              </p>
            </div>

            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-400">
                  Irys Swarms
                </span>
                <StatusBadge
                  label={
                    status.integrations.irys.operational
                      ? "operational"
                      : status.integrations.irys.configured
                        ? "configured"
                        : "demo-store"
                  }
                  tone={
                    status.integrations.irys.operational
                      ? "emerald"
                      : status.integrations.irys.configured
                        ? "amber"
                        : "zinc"
                  }
                />
              </div>
              <p className="mt-2 text-sm font-medium text-zinc-100">
                Mode: {status.integrations.irys.mode}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                {status.integrations.irys.detail}
              </p>
            </div>

            <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-400">
                  LLM Provider
                </span>
                <StatusBadge
                  label={
                    status.integrations.llm_provider.configured
                      ? "configured"
                      : "demo-only"
                  }
                  tone={
                    status.integrations.llm_provider.configured
                      ? "amber"
                      : "zinc"
                  }
                />
              </div>
              <p className="mt-2 text-sm font-medium text-zinc-100">
                {status.integrations.llm_provider.provider}
              </p>
              <p className="mt-1 text-xs text-zinc-500">
                {status.integrations.llm_provider.detail}
              </p>
            </div>
          </div>
        )}
      </section>

      <section aria-labelledby="recent-research-heading" className="space-y-3">
        <div className="flex items-center justify-between">
          <h2
            id="recent-research-heading"
            className="text-sm font-semibold uppercase tracking-wider text-zinc-400"
          >
            Recent Research Sessions
          </h2>
          <span className="text-xs text-zinc-500">
            {totalSessions} total session(s)
          </span>
        </div>

        {sessions.length === 0 ? (
          <div className="rounded-xl border border-dashed border-zinc-800 bg-zinc-900/20 p-8 text-center">
            <FolderKanban className="mx-auto h-8 w-8 text-zinc-600" />
            <h3 className="mt-3 text-sm font-medium text-zinc-200">
              No persisted research sessions yet
            </h3>
            <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-zinc-500">
              Create your first research session in the workspace to upload
              documents, run specialized agents, and inspect Blackboard state.
            </p>
            <Link
              href="/research"
              className="mt-4 inline-flex items-center gap-1.5 text-xs font-medium text-violet-400 hover:text-violet-300"
            >
              Go to Research Workspace
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        ) : (
          <div className="grid gap-3">
            {sessions.map((s) => (
              <div
                key={s.id}
                className="flex flex-col justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-4 sm:flex-row sm:items-center"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/research?sessionId=${s.id}`}
                      className="text-sm font-medium text-zinc-100 hover:text-violet-300"
                    >
                      {s.title}
                    </Link>
                    <StatusBadge label={s.status} tone={statusTone(s.status)} />
                    <StatusBadge label={s.execution_mode} tone="zinc" />
                  </div>
                  <p className="line-clamp-1 text-xs text-zinc-400">
                    {s.original_task}
                  </p>
                  <p className="text-[11px] text-zinc-500">
                    Sources: {s.source_count} • Executions: {s.execution_count}
                    {s.irys_blackboard_id
                      ? ` • Blackboard: ${s.irys_blackboard_id}`
                      : ""}
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <Link
                    href={`/research?sessionId=${s.id}`}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:border-zinc-600"
                  >
                    Open
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </Link>
                  <button
                    type="button"
                    onClick={() => void handleArchive(s.id)}
                    aria-label={`Archive ${s.title}`}
                    className="inline-flex items-center gap-1 rounded-md border border-zinc-800 px-2.5 py-1.5 text-xs text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                  >
                    <Archive className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {recentRuns.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-sm font-medium text-zinc-200">
            Recent Reproducible Research Runs
          </h2>
          <div className="grid gap-2">
            {recentRuns.map((run) => (
              <div
                key={run.id}
                className="flex items-center justify-between gap-3 rounded-xl border border-zinc-800 bg-zinc-900/40 px-4 py-3 text-xs"
              >
                <div className="flex items-center gap-3">
                  <Link
                    href={`/research-runs/${run.id}`}
                    className="font-medium text-emerald-300 hover:underline"
                  >
                    Run #{run.run_number}
                  </Link>
                  <StatusBadge label={run.status} tone={statusTone(run.status)} />
                  <span className="text-zinc-400">{run.reproducibility_status}</span>
                </div>
                <Link
                  href={`/research-runs/${run.id}`}
                  className="inline-flex items-center gap-1 text-zinc-300 hover:text-zinc-100"
                >
                  Inspect Manifest <ArrowUpRight className="h-3.5 w-3.5" />
                </Link>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
