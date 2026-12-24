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

export interface IrysStatus {
  enabled: boolean;
  configured: boolean;
  sdk_available: boolean;
  wallet_configured: boolean;
  rpc_configured?: boolean;
  wallet_status?: string;
  funding_status?: string;
  network: string;
  token: string;
  gateway_url: string;
  mainnet_allowed: boolean;
  is_mock: boolean;
  status: string;
  detail: string;
}

export interface IrysFundingAssessment {
  network: string;
  token: string;
  bundler_url: string;
  payload_bytes: number;
  price_atomic: string | null;
  balance_atomic: string | null;
  sufficient: boolean;
  funding_required_atomic: string | null;
  funding_status: string;
  wallet_configured: boolean;
  address: string | null;
  detail: string;
  transaction_submitted: boolean;
}

export interface IrysEligibilityPreview {
  research_run_id: string;
  artifact_type: string;
  schema_version: string;
  mime_type: string;
  content_size: number;
  content_hash: string;
  sanitization_status: string;
  public_disclosure_warning: string;
  network: string;
  irys_status: string;
  manifest_preview: Record<string, unknown>;
}

export interface IrysTransaction {
  id: string;
  artifact_id: string;
  network: string;
  token: string;
  transaction_id: string | null;
  uploader_address: string | null;
  gateway_url: string | null;
  is_mock: boolean;
  readback_at: string | null;
  verified_hash: string | null;
  verification_result: string;
  failure_code: string | null;
  failure_message: string | null;
  created_at: string;
}

export interface IrysArtifact {
  id: string;
  research_run_id: string;
  artifact_type: string;
  schema_version: string;
  content_hash: string;
  content_size: number;
  mime_type: string;
  sanitization_status: string;
  upload_status: string;
  verification_status: string;
  approved_by: string | null;
  approved_at: string | null;
  created_at: string;
  transactions: IrysTransaction[];
}
