export interface ResearchRun {
  id: string;
  workspace_id: string;
  research_session_id: string;
  execution_id: string | null;
  run_number: number;
  status: string;
  execution_mode: string;
  initiated_by: string;
  configuration_snapshot: Record<string, unknown>;
  agent_configuration_snapshot: Record<string, unknown>;
  provider_configuration_snapshot: Record<string, unknown>;
  source_manifest: Array<Record<string, unknown>>;
  execution_summary: string | null;
  result_manifest: Record<string, unknown> | null;
  error_summary: string | null;
  duration_ms: number | null;
  schema_version: string;
  reproducibility_status: string;
  reproduced_from_run_id: string | null;
  started_at: string | null;
  completed_at: string | null;
  failed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchRunManifestResponse {
  run: ResearchRun;
  reproducibility_notes: string[];
  exact_reproduction_possible: boolean;
  caveats: string[];
}

export interface ResearchRunComparison {
  id: string;
  workspace_id: string;
  research_session_id: string;
  run_a_id: string;
  run_b_id: string;
  algorithm_version: string;
  diff_payload: {
    run_a_number?: number;
    run_b_number?: number;
    configuration_changes?: Record<string, unknown>;
    sources_added?: Array<Record<string, unknown>>;
    sources_removed?: Array<Record<string, unknown>>;
    sources_changed?: Array<Record<string, unknown>>;
    claims_added?: Array<Record<string, unknown>>;
    claims_removed?: Array<Record<string, unknown>>;
    claims_changed?: Array<Record<string, unknown>>;
    metric_deltas?: Record<string, number>;
    summary?: string;
  };
  created_at: string;
}

export interface SourceVerification {
  id: string;
  workspace_id: string;
  research_session_id: string;
  source_id: string;
  research_run_id: string | null;
  verification_version: number;
  verification_status: string;
  verification_method: string;
  original_url: string | null;
  canonical_url: string | null;
  content_hash: string | null;
  domain: string | null;
  author_or_publisher: string | null;
  publication_date: string | null;
  mime_type: string | null;
  http_status: number | null;
  redirect_count: number | null;
  source_family_key: string | null;
  metadata_validation_result: Record<string, unknown> | null;
  verification_error: string | null;
  retrieved_at: string | null;
  verified_at: string | null;
  created_at: string;
}

export interface SessionSourceVerificationSummary {
  session_id: string;
  total_sources: number;
  verified_count: number;
  partially_verified_count: number;
  unverified_count: number;
  blocked_or_invalid_count: number;
  source_families: Array<{
    source_family_key: string;
    source_count: number;
    source_ids: string[];
    representative_domain_or_hash: string | null;
  }>;
  latest_verifications: SourceVerification[];
}

export type ReportType =
  | "executive_research_summary"
  | "full_evidence_backed_report"
  | "claim_verification_audit"
  | "contradiction_and_uncertainty_report"
  | "source_provenance_and_verification_report"
  | "research_run_comparison_report"
  | "knowledge_graph_and_discovery_report";

export type ReportFormat = "markdown" | "pdf" | "docx";

export interface ResearchReport {
  id: string;
  workspace_id: string;
  research_session_id: string;
  research_run_id: string;
  report_type: ReportType;
  report_format: ReportFormat;
  report_version: number;
  template_version: string;
  title: string;
  filename: string;
  storage_reference: string | null;
  content_hash: string | null;
  file_size_bytes: number | null;
  status: string;
  failure_summary: string | null;
  created_at: string;
}
