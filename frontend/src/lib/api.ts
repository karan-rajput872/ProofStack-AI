import type {
  IrysArtifact,
  IrysEligibilityPreview,
  IrysFundingAssessment,
  IrysStatus,
  ReportFormat,
  ReportType,
  ResearchReport,
  ResearchRun,
  ResearchRunComparison,
  ResearchRunManifestResponse,
  SessionSourceVerificationSummary,
  SourceVerification,
} from "@/types/reproducibility";
import type {
  KnowledgeGraphResponse,
  RelationshipCandidateView,
  RelationshipDiscoveryResult,
  ResearchRecommendationView,
  TimelineEventView,
  TopicView,
  WorkspaceIntelligenceDashboardView,
} from "@/types/intelligence";
import type {
  BlackboardStateView,
  ContradictionRecord,
  EvidenceRecord,
  ExecutionEventView,
  ExecutionResponse,
  ResearchClaim,
  ResearchGap,
  ResearchSession,
  ResearchSessionList,
  ResearchSource,
} from "@/types/research";
import type { ExecutionMode, SystemStatusResponse } from "@/types/system";

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const SESSION_TOKEN_KEY = "proofstack_access_token";
export const AUTH_CHANGE_EVENT = "proofstack:auth-change";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function notifyAuthChanged(principal?: AuthPrincipalInfo | null): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(AUTH_CHANGE_EVENT, { detail: principal }));
  }
}

export function getApiBaseUrl(): string {
  return process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || DEFAULT_API_BASE_URL;
}

function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage.getItem(SESSION_TOKEN_KEY);
  } catch {
    return null;
  }
}

function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token) {
      window.sessionStorage.setItem(SESSION_TOKEN_KEY, token);
    } else {
      window.sessionStorage.removeItem(SESSION_TOKEN_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getStoredToken();
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...init,
    credentials: "include",
    cache: "no-store",
    headers: {
      Accept: "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...init?.headers,
    },
  });

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as {
        error?: { message?: string };
        detail?: string;
      };
      message = errBody.error?.message || errBody.detail || message;
    } catch {
      // ignore non-JSON errors
    }
    throw new ApiError(message, response.status);
  }

  return (await response.json()) as T;
}

export async function fetchSystemStatus(
  signal?: AbortSignal,
): Promise<SystemStatusResponse> {
  return apiRequest<SystemStatusResponse>("/api/v1/system/status", {
    method: "GET",
    signal,
  });
}

export async function listSessions(
  limit = 20,
  offset = 0,
): Promise<ResearchSessionList> {
  return apiRequest<ResearchSessionList>(
    `/api/v1/research-sessions?limit=${limit}&offset=${offset}`,
  );
}

export async function createSession(payload: {
  title: string;
  original_task: string;
  execution_mode: ExecutionMode;
}): Promise<ResearchSession> {
  return apiRequest<ResearchSession>("/api/v1/research-sessions", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getSession(sessionId: string): Promise<ResearchSession> {
  return apiRequest<ResearchSession>(`/api/v1/research-sessions/${sessionId}`);
}

export async function archiveSession(
  sessionId: string,
): Promise<ResearchSession> {
  return apiRequest<ResearchSession>(
    `/api/v1/research-sessions/${sessionId}/archive`,
    { method: "POST" },
  );
}

export async function uploadSource(
  sessionId: string,
  file: File,
): Promise<ResearchSource> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<ResearchSource>(
    `/api/v1/research-sessions/${sessionId}/sources`,
    {
      method: "POST",
      body: formData,
    },
  );
}

export async function listSources(sessionId: string): Promise<ResearchSource[]> {
  return apiRequest<ResearchSource[]>(
    `/api/v1/research-sessions/${sessionId}/sources`,
  );
}

export async function listEvidence(
  sessionId: string,
): Promise<EvidenceRecord[]> {
  return apiRequest<EvidenceRecord[]>(
    `/api/v1/research-sessions/${sessionId}/evidence`,
  );
}

export async function listClaims(sessionId: string): Promise<ResearchClaim[]> {
  return apiRequest<ResearchClaim[]>(
    `/api/v1/research-sessions/${sessionId}/claims`,
  );
}

export async function listContradictions(
  sessionId: string,
): Promise<ContradictionRecord[]> {
  return apiRequest<ContradictionRecord[]>(
    `/api/v1/research-sessions/${sessionId}/contradictions`,
  );
}

export async function listGaps(sessionId: string): Promise<ResearchGap[]> {
  return apiRequest<ResearchGap[]>(
    `/api/v1/research-sessions/${sessionId}/gaps`,
  );
}

export async function startExecution(
  sessionId: string,
  executionMode: ExecutionMode,
): Promise<ExecutionResponse> {
  return apiRequest<ExecutionResponse>(
    `/api/v1/research-sessions/${sessionId}/executions`,
    {
      method: "POST",
      body: JSON.stringify({ execution_mode: executionMode, run_async: false }),
    },
  );
}

export async function getExecution(
  executionId: string,
): Promise<ExecutionResponse> {
  return apiRequest<ExecutionResponse>(`/api/v1/executions/${executionId}`);
}

export async function listExecutions(
  sessionId: string,
): Promise<ExecutionResponse[]> {
  return apiRequest<ExecutionResponse[]>(
    `/api/v1/research-sessions/${sessionId}/executions`,
  );
}

export async function getExecutionEvents(
  executionId: string,
): Promise<ExecutionEventView[]> {
  return apiRequest<ExecutionEventView[]>(
    `/api/v1/executions/${executionId}/events`,
  );
}

export async function getSessionBlackboard(
  sessionId: string,
): Promise<BlackboardStateView> {
  return apiRequest<BlackboardStateView>(
    `/api/v1/research-sessions/${sessionId}/blackboard`,
  );
}

export async function getKnowledgeGraph(
  sessionId: string,
  params?: {
    node_type?: string;
    relationship_type?: string;
    review_status?: string;
    q?: string;
    limit?: number;
  },
): Promise<KnowledgeGraphResponse> {
  const qs = new URLSearchParams();
  if (params?.node_type) qs.set("node_type", params.node_type);
  if (params?.relationship_type)
    qs.set("relationship_type", params.relationship_type);
  if (params?.review_status) qs.set("review_status", params.review_status);
  if (params?.q) qs.set("q", params.q);
  if (params?.limit) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return apiRequest<KnowledgeGraphResponse>(
    `/api/v1/research-sessions/${sessionId}/knowledge-graph${suffix}`,
  );
}

export async function syncKnowledgeGraph(sessionId: string): Promise<unknown> {
  return apiRequest(
    `/api/v1/research-sessions/${sessionId}/knowledge-graph/sync`,
    { method: "POST" },
  );
}

export async function discoverRelationships(
  sessionId: string,
  includeAi = false,
): Promise<RelationshipDiscoveryResult> {
  return apiRequest<RelationshipDiscoveryResult>(
    `/api/v1/research-sessions/${sessionId}/knowledge-graph/discover-relationships`,
    {
      method: "POST",
      body: JSON.stringify({ include_ai: includeAi }),
    },
  );
}

export async function listRelationshipCandidates(
  sessionId: string,
): Promise<RelationshipCandidateView[]> {
  return apiRequest<RelationshipCandidateView[]>(
    `/api/v1/research-sessions/${sessionId}/relationships`,
  );
}

export async function reviewRelationshipCandidate(
  sessionId: string,
  candidateId: string,
  decision: "accept" | "reject",
  rejectionReason?: string,
): Promise<unknown> {
  return apiRequest(
    `/api/v1/research-sessions/${sessionId}/relationships/${candidateId}/review`,
    {
      method: "POST",
      body: JSON.stringify({
        decision,
        rejection_reason: rejectionReason || null,
      }),
    },
  );
}

export async function getWorkspaceIntelligenceDashboard(
  signal?: AbortSignal,
): Promise<WorkspaceIntelligenceDashboardView> {
  return apiRequest<WorkspaceIntelligenceDashboardView>(
    "/api/v1/research-intelligence/dashboard",
    { method: "GET", signal },
  );
}

export async function listSessionTopics(
  sessionId: string,
): Promise<TopicView[]> {
  return apiRequest<TopicView[]>(
    `/api/v1/research-sessions/${sessionId}/topics`,
  );
}

export async function listSessionRecommendations(
  sessionId: string,
): Promise<ResearchRecommendationView[]> {
  return apiRequest<ResearchRecommendationView[]>(
    `/api/v1/research-sessions/${sessionId}/recommendations`,
  );
}

export async function getSessionTimeline(
  sessionId: string,
): Promise<TimelineEventView[]> {
  return apiRequest<TimelineEventView[]>(
    `/api/v1/research-sessions/${sessionId}/timeline`,
  );
}

export async function createAndRunSessionRun(
  sessionId: string,
  executionMode?: ExecutionMode,
  notes?: string,
): Promise<ResearchRun> {
  return apiRequest<ResearchRun>(
    `/api/v1/research-sessions/${sessionId}/runs`,
    {
      method: "POST",
      body: JSON.stringify({
        execution_mode: executionMode || null,
        notes: notes || null,
      }),
    },
  );
}

export async function listSessionRuns(
  sessionId: string,
): Promise<ResearchRun[]> {
  return apiRequest<ResearchRun[]>(
    `/api/v1/research-sessions/${sessionId}/runs`,
  );
}

export async function listWorkspaceRuns(
  limit = 20,
  signal?: AbortSignal,
): Promise<ResearchRun[]> {
  return apiRequest<ResearchRun[]>(`/api/v1/research-runs?limit=${limit}`, {
    method: "GET",
    signal,
  });
}

export async function getResearchRun(runId: string): Promise<ResearchRun> {
  return apiRequest<ResearchRun>(`/api/v1/research-runs/${runId}`);
}

export async function getResearchRunManifest(
  runId: string,
): Promise<ResearchRunManifestResponse> {
  return apiRequest<ResearchRunManifestResponse>(
    `/api/v1/research-runs/${runId}/manifest`,
  );
}

export async function reproduceResearchRun(
  runId: string,
  executionMode?: ExecutionMode,
  notes?: string,
): Promise<ResearchRun> {
  return apiRequest<ResearchRun>(`/api/v1/research-runs/${runId}/reproduce`, {
    method: "POST",
    body: JSON.stringify({
      execution_mode: executionMode || null,
      notes: notes || null,
    }),
  });
}

export async function compareResearchRuns(
  runAId: string,
  runBId: string,
): Promise<ResearchRunComparison> {
  return apiRequest<ResearchRunComparison>("/api/v1/research-runs/compare", {
    method: "POST",
    body: JSON.stringify({ run_a_id: runAId, run_b_id: runBId }),
  });
}

export async function registerUrlSource(
  sessionId: string,
  payload: {
    url: string;
    title?: string;
    author_or_publisher?: string;
    publication_date?: string;
    fetch_remote?: boolean;
  },
): Promise<SourceVerification> {
  return apiRequest<SourceVerification>(
    `/api/v1/research-sessions/${sessionId}/sources/url`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export async function verifySource(
  sessionId: string,
  sourceId: string,
  payload?: {
    author_or_publisher?: string;
    publication_date?: string;
    fetch_remote?: boolean;
  },
): Promise<SourceVerification> {
  return apiRequest<SourceVerification>(
    `/api/v1/research-sessions/${sessionId}/sources/${sourceId}/verify`,
    {
      method: "POST",
      body: JSON.stringify(payload || {}),
    },
  );
}

export async function getSourceVerificationSummary(
  sessionId: string,
): Promise<SessionSourceVerificationSummary> {
  return apiRequest<SessionSourceVerificationSummary>(
    `/api/v1/research-sessions/${sessionId}/sources/verification-summary`,
  );
}

export async function generateRunReport(
  runId: string,
  payload: {
    report_type: ReportType;
    report_format: ReportFormat;
    title?: string;
  },
): Promise<ResearchReport> {
  return apiRequest<ResearchReport>(`/api/v1/research-runs/${runId}/reports`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listRunReports(
  runId: string,
): Promise<ResearchReport[]> {
  return apiRequest<ResearchReport[]>(`/api/v1/research-runs/${runId}/reports`);
}

export async function listSessionReports(
  sessionId: string,
): Promise<ResearchReport[]> {
  return apiRequest<ResearchReport[]>(
    `/api/v1/research-sessions/${sessionId}/reports`,
  );
}

export function getReportDownloadUrl(reportId: string): string {
  return `${getApiBaseUrl()}/api/v1/reports/${reportId}/download`;
}

export async function downloadReport(
  reportId: string,
  filename: string,
): Promise<void> {
  const token = getStoredToken();
  const response = await fetch(getReportDownloadUrl(reportId), {
    method: "GET",
    credentials: "include",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    throw new ApiError(`Failed to download report (${response.status})`, response.status);
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}

export async function getIrysStatus(allowMock = false): Promise<IrysStatus> {
  return apiRequest<IrysStatus>(`/api/v1/irys/status?allow_mock=${allowMock ? "true" : "false"}`);
}

export async function getIrysFunding(
  payloadBytes = 1024,
  allowMock = false,
): Promise<IrysFundingAssessment> {
  return apiRequest<IrysFundingAssessment>(
    `/api/v1/irys/funding?payload_bytes=${payloadBytes}&allow_mock=${allowMock ? "true" : "false"}`,
  );
}

export async function previewIrysManifest(runId: string): Promise<IrysEligibilityPreview> {
  return apiRequest<IrysEligibilityPreview>(`/api/v1/irys/runs/${runId}/preview`);
}

export async function listIrysRunRecords(runId: string): Promise<IrysArtifact[]> {
  return apiRequest<IrysArtifact[]>(`/api/v1/irys/runs/${runId}/records`);
}

export async function uploadIrysManifest(
  runId: string,
  payload: { approved: boolean; approved_content_hash?: string; allow_mock?: boolean },
): Promise<IrysArtifact> {
  return apiRequest<IrysArtifact>(`/api/v1/irys/runs/${runId}/upload`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function verifyIrysTransaction(txRecordId: string): Promise<IrysArtifact> {
  return apiRequest<IrysArtifact>(`/api/v1/irys/transactions/${txRecordId}/verify`, {
    method: "POST",
  });
}

export interface AuthPrincipalInfo {
  workspace_id: string;
  auth_method: string;
  user_id: string | null;
  is_guest: boolean;
}

export interface AuthTokenInfo {
  access_token: string;
  token_type: string;
  user_id: string;
  workspace_id: string;
  display_name: string;
  is_guest: boolean;
  expires_at: string;
}

export async function createGuestSession(): Promise<AuthTokenInfo> {
  const res = await apiRequest<AuthTokenInfo>("/api/v1/auth/guest", { method: "POST" });
  setStoredToken(res.access_token);
  notifyAuthChanged({
    workspace_id: res.workspace_id,
    auth_method: "jwt_guest",
    user_id: res.user_id,
    is_guest: true,
  });
  return res;
}

export async function registerUser(
  email: string,
  password: string,
  displayName?: string,
): Promise<AuthTokenInfo> {
  const res = await apiRequest<AuthTokenInfo>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password, display_name: displayName || null }),
  });
  setStoredToken(res.access_token);
  notifyAuthChanged({
    workspace_id: res.workspace_id,
    auth_method: "jwt_user",
    user_id: res.user_id,
    is_guest: false,
  });
  return res;
}

export async function loginUser(
  email: string,
  password: string,
): Promise<AuthTokenInfo> {
  const res = await apiRequest<AuthTokenInfo>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(res.access_token);
  notifyAuthChanged({
    workspace_id: res.workspace_id,
    auth_method: "jwt_user",
    user_id: res.user_id,
    is_guest: false,
  });
  return res;
}

export async function logoutUser(): Promise<void> {
  try {
    await apiRequest("/api/v1/auth/logout", { method: "POST" });
  } finally {
    setStoredToken(null);
    notifyAuthChanged(null);
  }
}

export async function getCurrentIdentity(): Promise<AuthPrincipalInfo> {
  return apiRequest<AuthPrincipalInfo>("/api/v1/auth/me");
}
