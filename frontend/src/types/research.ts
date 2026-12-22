import type { ExecutionMode } from "./system";

export interface ResearchSession {
  id: string;
  workspace_id: string;
  title: string;
  original_task: string;
  normalized_task: string | null;
  description: string | null;
  status: string;
  execution_mode: ExecutionMode;
  irys_blackboard_id: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  completed_at: string | null;
  archived_at: string | null;
  error_code: string | null;
  error_message: string | null;
  source_count: number;
  execution_count: number;
}

export interface ResearchSessionList {
  items: ResearchSession[];
  total: number;
  limit: number;
  offset: number;
}

export interface ResearchSource {
  id: string;
  session_id: string;
  original_filename: string;
  normalized_filename: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  source_type: string;
  storage_backend: string;
  ingestion_status: string;
  error_message: string | null;
  evidence_count: number;
  warnings: string[];
  created_at: string;
}

export interface EvidenceRecord {
  id: string;
  session_id: string;
  source_id: string;
  source_filename: string | null;
  evidence_type: string;
  text: string;
  page_number: number | null;
  section_reference: string | null;
  content_hash: string;
  extraction_method: string;
  confidence: number;
  created_at: string;
}

export interface ResearchClaim {
  id: string;
  session_id: string;
  execution_id: string | null;
  claim_text: string;
  claim_type: string;
  verification_status: string;
  confidence: number;
  evidence_ids: string[];
  created_at: string;
}

export interface ContradictionRecord {
  id: string;
  session_id: string;
  execution_id: string | null;
  evidence_a_id: string | null;
  evidence_b_id: string | null;
  reason: string;
  temporal_or_scope_note: string | null;
  status: string;
  created_at: string;
}

export interface ResearchGap {
  id: string;
  session_id: string;
  execution_id: string | null;
  gap_type: string;
  description: string;
  severity: string;
  status: string;
  created_at: string;
}

export interface AgentExecutionView {
  id: string;
  agent_type: string;
  status: string;
  task_description: string;
  started_at: string | null;
  completed_at: string | null;
  retry_count: number;
  output_reference: string | null;
  error_message: string | null;
}

export interface ExecutionResponse {
  id: string;
  session_id: string;
  execution_number: number;
  status: string;
  execution_mode: ExecutionMode;
  started_at: string | null;
  completed_at: string | null;
  duration_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  summary_text: string | null;
  created_at: string;
  agent_executions: AgentExecutionView[];
}

export interface ExecutionEventView {
  id: string;
  session_id: string;
  execution_id: string;
  event_type: string;
  agent_id: string | null;
  message: string;
  created_at: string;
}

export interface BlackboardEntryView {
  id: string;
  type: string;
  app_type: string | null;
  label: string | null;
  content: string;
  confidence: number;
  status: string;
  source: Record<string, unknown> | null;
  tags: string[];
}

export interface BlackboardSignalView {
  id: string;
  type: string;
  content: string;
  priority: string;
  status: string;
}

export interface BlackboardStateView {
  blackboard_id: string;
  task: string;
  mode: "demo" | "mcp_stdio";
  entry_count: number;
  open_signal_count: number;
  disputed_count: number;
  entries: BlackboardEntryView[];
  signals: BlackboardSignalView[];
  persistence_note: string;
}
