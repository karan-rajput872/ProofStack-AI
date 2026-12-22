export interface KnowledgeGraphNodeView {
  id: string;
  workspace_id: string;
  research_session_id: string | null;
  node_type: string;
  entity_key: string;
  label: string;
  description: string | null;
  properties: Record<string, unknown> | null;
  source_entity_id: string | null;
  content_hash: string | null;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface KnowledgeGraphEdgeView {
  id: string;
  workspace_id: string;
  research_session_id: string | null;
  source_node_id: string;
  target_node_id: string;
  relationship_type: string;
  description: string | null;
  properties: Record<string, unknown> | null;
  confidence: number | null;
  provenance: Record<string, unknown> | null;
  discovery_method: string;
  review_status: string;
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
  reviewed_by: string | null;
}

export interface KnowledgeGraphResponse {
  session_id: string;
  workspace_id: string;
  nodes: KnowledgeGraphNodeView[];
  edges: KnowledgeGraphEdgeView[];
  node_count: number;
  edge_count: number;
  limit: number;
  offset: number;
}

export interface RelationshipCandidateView {
  id: string;
  source_node_id: string;
  target_node_id: string;
  proposed_relationship_type: string;
  explanation: string;
  confidence: number | null;
  discovery_method: string;
  review_status: string;
  reviewed_by: string | null;
  rejection_reason: string | null;
  created_at: string;
}

export interface RelationshipDiscoveryResult {
  session_id: string;
  deterministic_edges_created: number;
  candidates_created: number;
  candidates_deduped: number;
  ai_status: "not_requested" | "completed" | "provider_unavailable" | "failed";
  warnings: string[];
}

export interface WorkspaceIntelligenceDashboardView {
  workspace_id: string;
  total_sessions: number;
  total_sources: number;
  total_evidence: number;
  total_claims: number;
  supported_claims: number;
  contested_claims: number;
  contradicted_claims: number;
  claims_requiring_review: number;
  open_research_gaps: number;
  detected_contradictions: number;
  kg_nodes: number;
  kg_edges: number;
  pending_relationship_candidates: number;
  active_recommendations: number;
  identified_topics: number;
}

export interface TopicView {
  id: string;
  canonical_name: string;
  normalized_key: string;
  description: string | null;
  linked_entity_count: number;
}

export interface ResearchRecommendationView {
  id: string;
  recommendation_type: string;
  title: string;
  description: string;
  priority: string;
  rationale: string;
  status: string;
}

export interface TimelineEventView {
  event_type: string;
  entity_type: string;
  entity_id: string;
  title: string;
  description: string;
  timestamp: string | null;
}
