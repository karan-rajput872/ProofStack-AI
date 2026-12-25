"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  GitFork,
  RefreshCw,
  Search,
  Sparkles,
  Table2,
  X,
} from "lucide-react";

import {
  KnowledgeGraphCanvas,
  KnowledgeGraphTableFallback,
} from "@/components/KnowledgeGraphCanvas";
import { StatusBadge } from "@/components/StatusBadge";
import { AuthRequiredNotice } from "@/components/AuthRequiredNotice";
import {
  ApiError,
  AUTH_CHANGE_EVENT,
  discoverRelationships,
  getKnowledgeGraph,
  listRelationshipCandidates,
  listSessions,
  reviewRelationshipCandidate,
  syncKnowledgeGraph,
} from "@/lib/api";
import type {
  KnowledgeGraphEdgeView,
  KnowledgeGraphNodeView,
  KnowledgeGraphResponse,
  RelationshipCandidateView,
} from "@/types/intelligence";
import type { ResearchSession } from "@/types/research";

function KnowledgeGraphInner() {
  const searchParams = useSearchParams();
  const initialSessionId = searchParams.get("sessionId") || "";

  const [sessions, setSessions] = useState<ResearchSession[]>([]);
  const [sessionId, setSessionId] = useState(initialSessionId);
  const [graph, setGraph] = useState<KnowledgeGraphResponse | null>(null);
  const [candidates, setCandidates] = useState<RelationshipCandidateView[]>([]);
  const [authRequired, setAuthRequired] = useState(false);

  const [nodeType, setNodeType] = useState("");
  const [relationshipType, setRelationshipType] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [viewMode, setViewMode] = useState<"graph" | "table">("graph");

  const [selectedNode, setSelectedNode] =
    useState<KnowledgeGraphNodeView | null>(null);
  const [selectedEdge, setSelectedEdge] =
    useState<KnowledgeGraphEdgeView | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadGraphData = useCallback(
    async (targetSessionId: string) => {
      if (!targetSessionId) return;
      setLoading(true);
      setError(null);
      try {
        const [graphRes, candRes] = await Promise.all([
          getKnowledgeGraph(targetSessionId, {
            node_type: nodeType || undefined,
            relationship_type: relationshipType || undefined,
            review_status: reviewStatus || undefined,
            q: searchQuery || undefined,
            limit: 100,
          }),
          listRelationshipCandidates(targetSessionId),
        ]);
        setGraph(graphRes);
        setCandidates(candRes);
      } catch (err: unknown) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load knowledge graph.",
        );
      } finally {
        setLoading(false);
      }
    },
    [nodeType, relationshipType, reviewStatus, searchQuery],
  );

  useEffect(() => {
    const loadSessions = () => {
      listSessions(20, 0)
        .then((res) => {
          const items = res.items ?? [];
          setSessions(items);
          setAuthRequired(false);
          setError(null);
          if (!initialSessionId && items.length > 0) {
            setSessionId((prev) => prev || items[0].id);
          }
        })
        .catch((err: unknown) => {
          if (err instanceof ApiError && err.status === 401) {
            setAuthRequired(true);
            setError(null);
          } else {
            setError(
              err instanceof Error ? err.message : "Failed to load sessions.",
            );
          }
        });
    };
    loadSessions();
    window.addEventListener(AUTH_CHANGE_EVENT, loadSessions);
    return () => window.removeEventListener(AUTH_CHANGE_EVENT, loadSessions);
  }, [initialSessionId]);

  useEffect(() => {
    if (!sessionId) return;
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        return loadGraphData(sessionId);
      }
    });
    return () => {
      active = false;
    };
  }, [sessionId, loadGraphData]);

  async function handleSync() {
    if (!sessionId) return;
    setLoading(true);
    setNotice(null);
    try {
      await syncKnowledgeGraph(sessionId);
      await loadGraphData(sessionId);
      setNotice("Knowledge graph synchronized with latest session entities.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Sync failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDiscover() {
    if (!sessionId) return;
    setLoading(true);
    setNotice(null);
    try {
      const res = await discoverRelationships(sessionId, false);
      await loadGraphData(sessionId);
      setNotice(
        `Discovery complete: ${res.deterministic_edges_created} edges, ${res.candidates_created} new candidates.`,
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Discovery failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleReview(
    candidateId: string,
    decision: "accept" | "reject",
  ) {
    if (!sessionId) return;
    try {
      await reviewRelationshipCandidate(sessionId, candidateId, decision);
      await loadGraphData(sessionId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Review failed.");
    }
  }

  const pendingCandidates = candidates.filter(
    (c) => c.review_status === "pending",
  );

  return (
    <div className="space-y-6">
      {authRequired && <AuthRequiredNotice />}

      <div className="flex flex-col justify-between gap-3 border-b border-zinc-800/80 pb-5 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-50">
            Knowledge Graph Explorer
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Explore persisted entities, provenance edges, contradictions, and
            pending relationship candidates.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Select Research Session"
            value={sessionId}
            onChange={(e) => {
              setSelectedNode(null);
              setSelectedEdge(null);
              setSessionId(e.target.value);
            }}
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-100"
          >
            <option value="">-- Select session --</option>
            {sessions.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={!sessionId || loading}
            onClick={() => void loadGraphData(sessionId)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>

          <button
            type="button"
            disabled={!sessionId || loading}
            onClick={() => void handleSync()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Sync Graph
          </button>

          <button
            type="button"
            disabled={!sessionId || loading}
            onClick={() => void handleDiscover()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-violet-500 disabled:opacity-50"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Discover Relationships
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-200"
        >
          <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {notice && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-200">
          {notice}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/40 p-3">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-zinc-500" />
          <input
            aria-label="Search graph nodes"
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search node labels or descriptions..."
            className="w-full rounded-md border border-zinc-700 bg-zinc-950 py-1.5 pl-8 pr-3 text-xs text-zinc-100 placeholder:text-zinc-500"
          />
        </div>

        <select
          aria-label="Filter by node type"
          value={nodeType}
          onChange={(e) => setNodeType(e.target.value)}
          className="rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
        >
          <option value="">All node types</option>
          <option value="research_session">research_session</option>
          <option value="source">source</option>
          <option value="evidence">evidence</option>
          <option value="claim">claim</option>
          <option value="contradiction">contradiction</option>
          <option value="topic">topic</option>
          <option value="research_gap">research_gap</option>
        </select>

        <select
          aria-label="Filter by relationship type"
          value={relationshipType}
          onChange={(e) => setRelationshipType(e.target.value)}
          className="rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
        >
          <option value="">All relationships</option>
          <option value="SUPPORTS">SUPPORTS</option>
          <option value="CONTRADICTS">CONTRADICTS</option>
          <option value="DERIVED_FROM">DERIVED_FROM</option>
          <option value="BELONGS_TO">BELONGS_TO</option>
          <option value="SIMILAR_TO">SIMILAR_TO</option>
          <option value="PART_OF">PART_OF</option>
        </select>

        <select
          aria-label="Filter by review status"
          value={reviewStatus}
          onChange={(e) => setReviewStatus(e.target.value)}
          className="rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200"
        >
          <option value="">All review states</option>
          <option value="not_required">not_required</option>
          <option value="accepted">accepted</option>
          <option value="pending">pending</option>
        </select>

        <button
          type="button"
          onClick={() => {
            setNodeType("");
            setRelationshipType("");
            setReviewStatus("");
            setSearchQuery("");
          }}
          className="rounded-md border border-zinc-700 px-2.5 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
        >
          Clear
        </button>

        <button
          type="button"
          onClick={() =>
            setViewMode((v) => (v === "graph" ? "table" : "graph"))
          }
          className="inline-flex items-center gap-1.5 rounded-md border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-200 hover:bg-zinc-800"
        >
          {viewMode === "graph" ? (
            <>
              <Table2 className="h-3.5 w-3.5" />
              Accessible Table
            </>
          ) : (
            <>
              <GitFork className="h-3.5 w-3.5" />
              Interactive Graph
            </>
          )}
        </button>
      </div>

      {!sessionId ? (
        <div className="rounded-xl border border-dashed border-zinc-800 p-8 text-center text-sm text-zinc-400">
          Select or create a research session in{" "}
          <Link href="/research" className="text-violet-400 underline">
            Research Workspace
          </Link>{" "}
          to explore its knowledge graph.
        </div>
      ) : loading && !graph ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-8 text-center text-sm text-zinc-400">
          Loading knowledge graph...
        </div>
      ) : graph && graph.nodes.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 p-8 text-center text-sm text-zinc-400">
          No graph nodes found for this session. Click &ldquo;Sync Graph&rdquo;
          to synchronize session entities.
        </div>
      ) : graph ? (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>
                Showing {graph.nodes.length} of {graph.node_count} nodes •{" "}
                {graph.edges.length} of {graph.edge_count} edges
              </span>
              {graph.node_count > graph.nodes.length && (
                <span className="text-amber-300">
                  Bounded to {graph.limit} nodes; use filters to narrow scope.
                </span>
              )}
            </div>

            {viewMode === "graph" ? (
              <KnowledgeGraphCanvas
                nodes={graph.nodes}
                edges={graph.edges}
                selectedNodeId={selectedNode?.id ?? null}
                selectedEdgeId={selectedEdge?.id ?? null}
                onSelectNode={(n) => {
                  setSelectedEdge(null);
                  setSelectedNode(n);
                }}
                onSelectEdge={(e) => {
                  setSelectedNode(null);
                  setSelectedEdge(e);
                }}
              />
            ) : (
              <KnowledgeGraphTableFallback
                nodes={graph.nodes}
                edges={graph.edges}
                onSelectNode={(n) => {
                  setSelectedEdge(null);
                  setSelectedNode(n);
                }}
                onSelectEdge={(e) => {
                  setSelectedNode(null);
                  setSelectedEdge(e);
                }}
              />
            )}
          </div>

          <div className="space-y-4">
            {selectedNode && (
              <section
                aria-label="Node Detail Panel"
                className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 text-xs"
              >
                <div className="flex items-center justify-between">
                  <StatusBadge label={selectedNode.node_type} tone="zinc" />
                  <Link
                    href={`/research?sessionId=${sessionId}`}
                    className="text-violet-400 hover:underline"
                  >
                    Open in Workspace
                  </Link>
                </div>
                <h2 className="text-sm font-semibold text-zinc-100">
                  {selectedNode.label}
                </h2>
                {selectedNode.description && (
                  <p className="leading-relaxed text-zinc-300">
                    {selectedNode.description}
                  </p>
                )}
                <p className="text-[11px] text-zinc-500">
                  Entity Key: {selectedNode.entity_key}
                </p>
              </section>
            )}

            {selectedEdge && (
              <section
                aria-label="Edge Detail Panel"
                className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 text-xs"
              >
                <div className="flex items-center justify-between">
                  <StatusBadge
                    label={selectedEdge.relationship_type}
                    tone="amber"
                  />
                  <StatusBadge
                    label={selectedEdge.discovery_method}
                    tone="zinc"
                  />
                </div>
                <p className="text-zinc-200">
                  {selectedEdge.description || "Directed relationship."}
                </p>
                <p className="text-[11px] text-zinc-400">
                  Review Status: {selectedEdge.review_status}
                  {selectedEdge.confidence !== null
                    ? ` • Confidence: ${selectedEdge.confidence}`
                    : ""}
                </p>
              </section>
            )}

            <section
              aria-label="Pending Relationship Candidates"
              className="space-y-2.5 rounded-xl border border-zinc-800 bg-zinc-900/40 p-4"
            >
              <h2 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                Pending Relationship Review ({pendingCandidates.length})
              </h2>
              {pendingCandidates.length === 0 ? (
                <p className="text-xs text-zinc-500">
                  No pending candidates. Run &ldquo;Discover Relationships&rdquo;
                  to check for candidate links.
                </p>
              ) : (
                pendingCandidates.map((c) => (
                  <div
                    key={c.id}
                    className="space-y-2 rounded-lg border border-zinc-800 bg-zinc-950/70 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <StatusBadge
                        label={c.proposed_relationship_type}
                        tone="amber"
                      />
                      <span className="text-[11px] text-zinc-500">
                        {c.discovery_method}
                      </span>
                    </div>
                    <p className="text-zinc-300">{c.explanation}</p>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => void handleReview(c.id, "accept")}
                        className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-medium text-white hover:bg-emerald-500"
                      >
                        <Check className="h-3 w-3" />
                        Accept
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleReview(c.id, "reject")}
                        className="inline-flex items-center gap-1 rounded border border-zinc-700 px-2.5 py-1 text-[11px] text-zinc-300 hover:bg-zinc-800"
                      >
                        <X className="h-3 w-3" />
                        Reject
                      </button>
                    </div>
                  </div>
                ))
              )}
            </section>
          </div>
        </div>
      ) : null}
    </div>
  );
}

export default function KnowledgeGraphPage() {
  return (
    <Suspense
      fallback={
        <div className="p-6 text-sm text-zinc-400">
          Loading Knowledge Graph Explorer...
        </div>
      }
    >
      <KnowledgeGraphInner />
    </Suspense>
  );
}
