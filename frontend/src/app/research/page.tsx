"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  Database,
  Download,
  FileText,
  GitCompare,
  Play,
  Plus,
  ShieldCheck,
  Upload,
} from "lucide-react";

import { StatusBadge } from "@/components/StatusBadge";
import { AuthRequiredNotice } from "@/components/AuthRequiredNotice";
import {
  ApiError,
  AUTH_CHANGE_EVENT,
  compareResearchRuns,
  createSession,
  downloadReport,
  fetchSystemStatus,
  generateRunReport,
  getExecution,
  getExecutionEvents,
  getSession,
  getSessionBlackboard,
  getSourceVerificationSummary,
  listClaims,
  listContradictions,
  listEvidence,
  listExecutions,
  listGaps,
  listSessionReports,
  listSessionRuns,
  listSessions,
  listSources,
  startExecution,
  uploadSource,
  verifySource,
} from "@/lib/api";
import type {
  ResearchReport,
  ResearchRun,
  ResearchRunComparison,
  SessionSourceVerificationSummary,
} from "@/types/reproducibility";
import type {
  BlackboardStateView,
  ContradictionRecord,
  EvidenceRecord,
  ExecutionEventView,
  ExecutionResponse,
  ResearchClaim,
  ResearchGap,
  ResearchSession,
  ResearchSource,
} from "@/types/research";
import type { ExecutionMode } from "@/types/system";

type InspectorTab = "summary" | "evidence" | "contradictions" | "blackboard";

function ResearchWorkspaceInner() {
  const searchParams = useSearchParams();
  const initialSessionId = searchParams.get("sessionId");

  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [activeSession, setActiveSession] = useState<ResearchSession | null>(
    null,
  );
  const [title, setTitle] = useState("");
  const [taskPrompt, setTaskPrompt] = useState("");
  const [mode, setMode] = useState<ExecutionMode>("demo");

  const [sources, setSources] = useState<ResearchSource[]>([]);
  const [evidence, setEvidence] = useState<EvidenceRecord[]>([]);
  const [claims, setClaims] = useState<ResearchClaim[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionRecord[]>(
    [],
  );
  const [gaps, setGaps] = useState<ResearchGap[]>([]);
  const [executions, setExecutions] = useState<ExecutionResponse[]>([]);
  const [events, setEvents] = useState<ExecutionEventView[]>([]);
  const [blackboard, setBlackboard] = useState<BlackboardStateView | null>(
    null,
  );
  const [runs, setRuns] = useState<ResearchRun[]>([]);
  const [verSummary, setVerSummary] =
    useState<SessionSourceVerificationSummary | null>(null);
  const [reports, setReports] = useState<ResearchReport[]>([]);
  const [compareRunA, setCompareRunA] = useState<string>("");
  const [compareRunB, setCompareRunB] = useState<string>("");
  const [comparison, setComparison] = useState<ResearchRunComparison | null>(
    null,
  );

  const [tab, setTab] = useState<InspectorTab>("summary");
  const [busy, setBusy] = useState(false);
  const [execProgress, setExecProgress] = useState<string | null>(null);
  const [timedOutExecId, setTimedOutExecId] = useState<string | null>(null);
  const [liveAiAvailable, setLiveAiAvailable] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function clearWorkspaceState() {
    setSessions([]);
    setActiveSession(null);
    setSources([]);
    setEvidence([]);
    setClaims([]);
    setContradictions([]);
    setGaps([]);
    setExecutions([]);
    setEvents([]);
    setBlackboard(null);
    setRuns([]);
    setVerSummary(null);
    setReports([]);
    setComparison(null);
    setTimedOutExecId(null);
  }

  async function refreshSessionData(sessionId: string) {
    try {
      const [sess, srcs, evs, cls, cons, gs, exes, bb, runList, verSum, repList] =
        await Promise.all([
          getSession(sessionId),
          listSources(sessionId),
          listEvidence(sessionId),
          listClaims(sessionId),
          listContradictions(sessionId),
          listGaps(sessionId),
          listExecutions(sessionId),
          getSessionBlackboard(sessionId),
          listSessionRuns(sessionId).catch(() => []),
          getSourceVerificationSummary(sessionId).catch(() => null),
          listSessionReports(sessionId).catch(() => []),
        ]);
      setActiveSession(sess);
      setSources(srcs);
      setEvidence(evs);
      setClaims(cls);
      setContradictions(cons);
      setGaps(gs);
      setExecutions(exes);
      setBlackboard(bb);
      setRuns(runList);
      setVerSummary(verSum);
      setReports(repList);
      if (runList.length >= 2) {
        setCompareRunA((prev) => prev || runList[1].id);
        setCompareRunB((prev) => prev || runList[0].id);
      }
      if (exes.length > 0) {
        const latestEvents = await getExecutionEvents(exes[0].id);
        setEvents(latestEvents);
      } else {
        setEvents([]);
      }
      setError(null);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to load session data.",
      );
    }
  }

  useEffect(() => {
    fetchSystemStatus()
      .then((sys) => setLiveAiAvailable(Boolean(sys.integrations.llm_provider.operational)))
      .catch(() => setLiveAiAvailable(false));

    const loadWorkspaceSessions = () => {
      listSessions(20, 0)
        .then((data) => {
          setSessions(data.items);
          setAuthRequired(false);
          setError(null);
          if (initialSessionId) {
            void refreshSessionData(initialSessionId);
          }
        })
        .catch((err: unknown) => {
          if (err instanceof ApiError && err.status === 401) {
            clearWorkspaceState();
            setAuthRequired(true);
            setError(null);
          } else {
            setError(
              err instanceof Error
                ? err.message
                : "Backend unreachable. Start FastAPI on port 8000.",
            );
          }
        });
    };
    loadWorkspaceSessions();
    window.addEventListener(AUTH_CHANGE_EVENT, loadWorkspaceSessions);
    return () => window.removeEventListener(AUTH_CHANGE_EVENT, loadWorkspaceSessions);
  }, [initialSessionId]);

  async function handleCreateSession(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!taskPrompt.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await createSession({
        title: title.trim() || taskPrompt.trim().slice(0, 60),
        original_task: taskPrompt.trim(),
        execution_mode: mode,
      });
      setTitle("");
      setTaskPrompt("");
      const updatedList = await listSessions(20, 0);
      setSessions(updatedList.items);
      await refreshSessionData(created.id);
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Failed to create session.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleFileUpload(file: File | null) {
    if (!file || !activeSession || busy) return;
    setBusy(true);
    setError(null);
    try {
      await uploadSource(activeSession.id, file);
      await refreshSessionData(activeSession.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "File upload failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleRunExecution() {
    if (!activeSession || busy) return;
    setBusy(true);
    setError(null);
    setTimedOutExecId(null);
    setExecProgress("Starting 6-agent research execution...");
    try {
      const started = await startExecution(
        activeSession.id,
        activeSession.execution_mode,
      );
      let current = started;
      const deadline = Date.now() + 90_000;
      while (
        (current.status === "queued" || current.status === "running") &&
        Date.now() < deadline
      ) {
        setExecProgress(`Execution ${current.status} — awaiting 6-agent pipeline...`);
        await new Promise((resolve) => setTimeout(resolve, 1000));
        current = await getExecution(current.id);
      }
      if (current.status === "queued" || current.status === "running") {
        setTimedOutExecId(current.id);
      }
      await refreshSessionData(activeSession.id);
      const updatedList = await listSessions(20, 0);
      setSessions(updatedList.items);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Execution failed.");
    } finally {
      setExecProgress(null);
      setBusy(false);
    }
  }

  async function handleCheckExecutionStatus(executionId: string) {
    if (!activeSession || busy) return;
    setBusy(true);
    setError(null);
    try {
      const current = await getExecution(executionId);
      if (current.status !== "queued" && current.status !== "running") {
        setTimedOutExecId(null);
      }
      await refreshSessionData(activeSession.id);
      const updatedList = await listSessions(20, 0);
      setSessions(updatedList.items);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to refresh execution status.");
    } finally {
      setBusy(false);
    }
  }

  const latestExecution = executions[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 border-b border-zinc-800/80 pb-5 sm:flex-row sm:items-center">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">
              Research Workspace
            </h1>
            {activeSession ? (
              <StatusBadge
                label={`${activeSession.execution_mode.toUpperCase()} • ${activeSession.status}`}
                tone={
                  activeSession.status === "completed"
                    ? "emerald"
                    : activeSession.status === "partially_completed"
                      ? "amber"
                      : "zinc"
                }
              />
            ) : (
              <StatusBadge label="Select or Create Session" tone="zinc" />
            )}
          </div>
          <p className="mt-1 text-sm text-zinc-400">
            Create persistent sessions, ingest source documents, run
            multi-agent research, and inspect Blackboard state.
          </p>
        </div>

        {sessions.length > 0 && (
          <select
            aria-label="Select Research Session"
            value={activeSession?.id ?? ""}
            onChange={(e) => {
              if (e.target.value) void refreshSessionData(e.target.value);
            }}
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-zinc-100"
          >
            <option value="">-- Open existing session --</option>
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title} ({s.status})
              </option>
            ))}
          </select>
        )}
      </div>

      {authRequired && <AuthRequiredNotice />}

      {execProgress && (
        <div
          role="status"
          className="rounded-xl border border-violet-500/30 bg-violet-500/10 p-3 text-xs text-violet-200"
        >
          {execProgress}
        </div>
      )}

      {timedOutExecId && (
        <div
          role="alert"
          className="flex flex-col justify-between gap-2 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200 sm:flex-row sm:items-center"
        >
          <span>
            Polling timed out for execution <code className="font-mono">{timedOutExecId}</code>.
            The research pipeline may still be running remotely.
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void handleCheckExecutionStatus(timedOutExecId)}
            className="shrink-0 rounded-md border border-amber-400/40 bg-amber-500/20 px-2.5 py-1 font-medium text-amber-100 hover:bg-amber-500/30 disabled:opacity-50"
          >
            Check Execution Status
          </button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      <form
        onSubmit={handleCreateSession}
        className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 sm:p-5"
      >
        <div className="flex items-center justify-between">
          <label
            htmlFor="research-task-input"
            className="text-xs font-semibold uppercase tracking-wider text-zinc-400"
          >
            New Research Session
          </label>
          <select
            aria-label="Execution Mode"
            value={mode}
            onChange={(e) => setMode(e.target.value as ExecutionMode)}
            className="rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1 text-xs text-zinc-200"
          >
            <option value="demo">Demo Mode (Deterministic)</option>
            <option value="live" disabled={!liveAiAvailable}>
              {liveAiAvailable
                ? "Live Mode (Gemini AI)"
                : "Live Mode (Unavailable — Demo Mode Active)"}
            </option>
          </select>
        </div>

        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Session title (e.g., Urban Air Pollution Study)"
          className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3.5 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-violet-500 focus:outline-none"
        />

        <div className="flex flex-col gap-3 sm:flex-row">
          <input
            id="research-task-input"
            type="text"
            value={taskPrompt}
            onChange={(e) => setTaskPrompt(e.target.value)}
            placeholder="Enter research objective (min 10 characters)..."
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3.5 py-2.5 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-violet-500 focus:outline-none"
          />
          <button
            type="submit"
            disabled={busy || taskPrompt.trim().length < 10}
            className="inline-flex shrink-0 items-center justify-center gap-2 rounded-lg bg-violet-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-violet-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Plus className="h-4 w-4" />
            Create Session
          </button>
        </div>
      </form>

      {activeSession && (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-6 lg:col-span-2">
            <section className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
              <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
                <div>
                  <h2 className="text-base font-semibold text-zinc-100">
                    {activeSession.title}
                  </h2>
                  <p className="mt-1 text-xs text-zinc-400">
                    {activeSession.original_task}
                  </p>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void handleRunExecution()}
                  className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  <Play className="h-3.5 w-3.5" />
                  Run Research
                </button>
              </div>

              {latestExecution && (
                <div className="grid gap-2 sm:grid-cols-3">
                  {latestExecution.agent_executions.map((agent) => (
                    <div
                      key={agent.id}
                      className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-2.5"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-medium capitalize text-zinc-200">
                          {agent.agent_type}
                        </span>
                        <StatusBadge
                          label={agent.status}
                          tone={
                            agent.status === "completed"
                              ? "emerald"
                              : agent.status === "failed"
                                ? "rose"
                                : "amber"
                          }
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap gap-1 border-b border-zinc-800 pb-2">
                {(
                  [
                    ["summary", "Summary & Claims"],
                    ["evidence", `Evidence (${evidence.length})`],
                    [
                      "contradictions",
                      `Conflicts & Gaps (${contradictions.length + gaps.length})`,
                    ],
                    ["blackboard", "Irys Blackboard"],
                  ] as const
                ).map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setTab(key)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors ${
                      tab === key
                        ? "bg-zinc-800 text-zinc-100"
                        : "text-zinc-400 hover:text-zinc-200"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {tab === "summary" && (
                <div className="space-y-4">
                  {latestExecution?.summary_text ? (
                    <pre className="whitespace-pre-wrap rounded-lg border border-zinc-800 bg-zinc-950 p-4 font-sans text-xs leading-relaxed text-zinc-200">
                      {latestExecution.summary_text}
                    </pre>
                  ) : (
                    <p className="text-xs text-zinc-500">
                      Upload source documents (optional) and click &ldquo;Run
                      Research&rdquo; to execute the multi-agent pipeline.
                    </p>
                  )}

                  {claims.length > 0 && (
                    <div className="space-y-2">
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                        Evaluated Claims
                      </h3>
                      {claims.map((c) => (
                        <div
                          key={c.id}
                          className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <StatusBadge
                              label={c.verification_status}
                              tone={
                                c.verification_status === "supported"
                                  ? "emerald"
                                  : c.verification_status === "contradicted"
                                    ? "rose"
                                    : "amber"
                              }
                            />
                            <span className="text-[11px] text-zinc-500">
                              Confidence: {(c.confidence * 100).toFixed(0)}%
                            </span>
                          </div>
                          <p className="mt-2 text-xs text-zinc-200">
                            {c.claim_text}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {tab === "evidence" && (
                <div className="space-y-2.5">
                  {evidence.length === 0 ? (
                    <p className="text-xs text-zinc-500">
                      No extracted evidence yet. Upload a PDF, DOCX, TXT, or CSV
                      file in the Sources panel.
                    </p>
                  ) : (
                    evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-zinc-400">
                          <span className="font-medium text-violet-300">
                            {ev.source_filename || "Source"}{" "}
                            {ev.section_reference
                              ? `• ${ev.section_reference}`
                              : ""}
                          </span>
                          <span>
                            {ev.extraction_method} • Hash{" "}
                            {ev.content_hash.slice(0, 8)}
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs leading-relaxed text-zinc-200">
                          {ev.text}
                        </p>
                      </div>
                    ))
                  )}
                </div>
              )}

              {tab === "contradictions" && (
                <div className="space-y-4">
                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                      Contradictions ({contradictions.length})
                    </h3>
                    {contradictions.length === 0 ? (
                      <p className="text-xs text-zinc-500">
                        No contradictions detected.
                      </p>
                    ) : (
                      contradictions.map((con) => (
                        <div
                          key={con.id}
                          className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3"
                        >
                          <p className="text-xs font-medium text-rose-200">
                            {con.reason}
                          </p>
                          {con.temporal_or_scope_note && (
                            <p className="mt-1 text-[11px] text-zinc-400">
                              Context: {con.temporal_or_scope_note}
                            </p>
                          )}
                        </div>
                      ))
                    )}
                  </div>

                  <div className="space-y-2">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                      Unresolved Research Gaps ({gaps.length})
                    </h3>
                    {gaps.length === 0 ? (
                      <p className="text-xs text-zinc-500">
                        No open research gaps recorded.
                      </p>
                    ) : (
                      gaps.map((g) => (
                        <div
                          key={g.id}
                          className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-medium uppercase text-amber-300">
                              {g.gap_type}
                            </span>
                            <StatusBadge label={g.severity} tone="amber" />
                          </div>
                          <p className="mt-1 text-xs text-zinc-200">
                            {g.description}
                          </p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}

              {tab === "blackboard" && (
                <div className="space-y-3">
                  {blackboard ? (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs">
                        <div className="flex items-center gap-2">
                          <Database className="h-4 w-4 text-violet-400" />
                          <span className="font-medium text-zinc-100">
                            ID: {blackboard.blackboard_id}
                          </span>
                          <StatusBadge label={blackboard.mode} tone="zinc" />
                        </div>
                        <span className="text-zinc-400">
                          Entries: {blackboard.entry_count} • Open Signals:{" "}
                          {blackboard.open_signal_count} • Disputed:{" "}
                          {blackboard.disputed_count}
                        </span>
                      </div>
                      <p className="text-[11px] text-zinc-500">
                        {blackboard.persistence_note}
                      </p>
                      <div className="space-y-2">
                        {blackboard.entries.map((entry) => (
                          <div
                            key={entry.id}
                            className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                          >
                            <div className="flex items-center justify-between text-[11px]">
                              <span className="font-medium text-violet-300">
                                [{entry.id}] {entry.app_type || entry.type}
                              </span>
                              <StatusBadge
                                label={entry.status}
                                tone={
                                  entry.status === "disputed" ? "rose" : "zinc"
                                }
                              />
                            </div>
                            <p className="mt-1 text-xs text-zinc-200">
                              {entry.content}
                            </p>
                          </div>
                        ))}
                      </div>
                    </>
                  ) : (
                    <p className="text-xs text-zinc-500">
                      Blackboard state not initialized yet.
                    </p>
                  )}
                </div>
              )}
            </section>
          </div>

          <div className="space-y-6">
            <section className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                  <FileText className="h-4 w-4 text-violet-400" />
                  <h2>Sources ({sources.length})</h2>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1 text-xs font-medium text-zinc-200 hover:border-zinc-600">
                  <Upload className="h-3.5 w-3.5" />
                  Upload
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.csv"
                    className="hidden"
                    onChange={(e) =>
                      void handleFileUpload(e.target.files?.[0] ?? null)
                    }
                  />
                </label>
              </div>
              <p className="text-[11px] text-zinc-500">
                Supported: .pdf, .docx, .txt, .csv
              </p>

              <div className="space-y-2">
                {sources.map((src) => {
                  const latestVer = verSummary?.latest_verifications.find(
                    (v) => v.source_id === src.id,
                  );
                  return (
                    <div
                      key={src.id}
                      className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-2.5 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-medium text-zinc-200">
                          {src.original_filename}
                        </span>
                        <StatusBadge
                          label={latestVer?.verification_status ?? src.ingestion_status}
                          tone={
                            latestVer?.verification_status === "verified" ||
                            src.ingestion_status === "completed"
                              ? "emerald"
                              : "amber"
                          }
                        />
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-zinc-500">
                        <span>
                          Evidence: {src.evidence_count} • SHA-256:{" "}
                          {src.sha256_checksum.slice(0, 12)}...
                        </span>
                        <button
                          type="button"
                          disabled={busy || !activeSession}
                          onClick={async () => {
                            if (!activeSession) return;
                            setBusy(true);
                            try {
                              await verifySource(activeSession.id, src.id);
                              await refreshSessionData(activeSession.id);
                            } catch (err: unknown) {
                              setError(
                                err instanceof Error
                                  ? err.message
                                  : "Verification failed.",
                              );
                            } finally {
                              setBusy(false);
                            }
                          }}
                          className="inline-flex items-center gap-1 text-emerald-400 hover:underline disabled:opacity-50"
                        >
                          <ShieldCheck className="h-3 w-3" /> Verify
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>

            <section className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                  <GitCompare className="h-4 w-4 text-emerald-400" />
                  <h2>Runs &amp; Reproducibility ({runs.length})</h2>
                </div>
              </div>
              {runs.length === 0 ? (
                <p className="text-xs text-zinc-500">
                  Start an execution to create a reproducible run record.
                </p>
              ) : (
                <div className="space-y-2">
                  {runs.slice(0, 5).map((r) => (
                    <div
                      key={r.id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 p-2.5 text-xs"
                    >
                      <div>
                        <Link
                          href={`/research-runs/${r.id}`}
                          className="font-medium text-emerald-300 hover:underline"
                        >
                          Run #{r.run_number}
                        </Link>
                        <p className="text-[11px] text-zinc-500">
                          {r.reproducibility_status} • {r.execution_mode}
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={async () => {
                          setBusy(true);
                          try {
                            await generateRunReport(r.id, {
                              report_type: "full_evidence_backed_report",
                              report_format: "markdown",
                            });
                            if (activeSession) {
                              await refreshSessionData(activeSession.id);
                            }
                          } catch (err: unknown) {
                            setError(
                              err instanceof Error
                                ? err.message
                                : "Report export failed.",
                            );
                          } finally {
                            setBusy(false);
                          }
                        }}
                        className="rounded border border-zinc-700 px-2 py-1 text-[11px] text-zinc-200 hover:bg-zinc-800"
                      >
                        Export MD
                      </button>
                    </div>
                  ))}
                  {runs.length >= 2 && (
                    <div className="space-y-2 border-t border-zinc-800 pt-2">
                      <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                        <select
                          aria-label="Compare run A"
                          value={compareRunA}
                          onChange={(e) => setCompareRunA(e.target.value)}
                          className="w-1/2 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-zinc-200"
                        >
                          {runs.map((r) => (
                            <option key={r.id} value={r.id}>
                              Run #{r.run_number}
                            </option>
                          ))}
                        </select>
                        <select
                          aria-label="Compare run B"
                          value={compareRunB}
                          onChange={(e) => setCompareRunB(e.target.value)}
                          className="w-1/2 rounded border border-zinc-700 bg-zinc-950 px-2 py-1 text-zinc-200"
                        >
                          {runs.map((r) => (
                            <option key={r.id} value={r.id}>
                              Run #{r.run_number}
                            </option>
                          ))}
                        </select>
                      </div>
                      <button
                        type="button"
                        disabled={busy || !compareRunA || !compareRunB}
                        onClick={async () => {
                          setBusy(true);
                          try {
                            const res = await compareResearchRuns(
                              compareRunA,
                              compareRunB,
                            );
                            setComparison(res);
                          } catch (err: unknown) {
                            setError(
                              err instanceof Error
                                ? err.message
                                : "Comparison failed.",
                            );
                          } finally {
                            setBusy(false);
                          }
                        }}
                        className="w-full rounded border border-emerald-500/40 bg-emerald-500/10 py-1 text-xs text-emerald-300 hover:bg-emerald-500/20"
                      >
                        Compare Selected Runs
                      </button>
                      {comparison && (
                        <p className="rounded border border-zinc-800 bg-zinc-950 p-2 text-[11px] text-zinc-300">
                          {comparison.diff_payload.summary}
                        </p>
                      )}
                    </div>
                  )}
                  {reports.length > 0 && (
                    <div className="space-y-1 border-t border-zinc-800 pt-2">
                      <p className="text-[11px] font-medium text-zinc-400">
                        Generated Reports ({reports.length})
                      </p>
                      {reports.slice(0, 3).map((rep) => (
                        <button
                          key={rep.id}
                          type="button"
                          onClick={() =>
                            void downloadReport(rep.id, rep.filename).catch((e: unknown) =>
                              setError(e instanceof Error ? e.message : "Download failed."),
                            )
                          }
                          className="flex w-full items-center justify-between rounded border border-zinc-800 bg-zinc-950 px-2 py-1 text-left text-[11px] text-sky-300 hover:bg-zinc-900"
                        >
                          <span className="truncate">{rep.filename}</span>
                          <Download className="h-3 w-3 shrink-0" />
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>

            <section className="space-y-3 rounded-xl border border-zinc-800 bg-zinc-900/40 p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <Activity className="h-4 w-4 text-violet-400" />
                <h2>Execution Timeline</h2>
              </div>
              {events.length === 0 ? (
                <p className="text-xs text-zinc-500">
                  No execution events recorded yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {events.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-2.5 text-xs"
                    >
                      <span className="font-medium text-violet-300">
                        {ev.event_type}
                      </span>
                      <p className="mt-0.5 text-zinc-300">{ev.message}</p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ResearchWorkspacePage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-sm text-zinc-400">
          Loading research workspace...
        </div>
      }
    >
      <ResearchWorkspaceInner />
    </Suspense>
  );
}
