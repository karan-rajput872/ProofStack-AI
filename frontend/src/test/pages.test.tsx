import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import React from "react";

import HomePage from "@/app/page";
import DashboardPage from "@/app/dashboard/page";
import ResearchWorkspacePage from "@/app/research/page";
import KnowledgeGraphPage from "@/app/knowledge-graph/page";
import ResearchRunDetailPage from "@/app/research-runs/[runId]/page";
import { IrysProvenancePanel } from "@/components/IrysProvenancePanel";
import { Navbar } from "@/components/Navbar";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useSearchParams: () => new URLSearchParams(),
  useParams: () => ({ runId: "run-123" }),
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock("@xyflow/react", () => ({
  ReactFlow: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="react-flow-mock">{children}</div>
  ),
  Background: () => null,
  Controls: () => null,
  MiniMap: () => null,
  MarkerType: { ArrowClosed: "arrowclosed" },
}));

const SYSTEM_STATUS_MOCK = {
  service: {
    name: "proofstack-ai-backend",
    version: "0.1.0",
    status: "running",
    execution_mode: "demo",
  },
  configuration: { valid: true, issues: [] },
  integrations: {
    database: {
      configured: false,
      reachable: false,
      operational: false,
      engine: "postgresql",
      detail: "Using SQLite dev store",
    },
    irys: {
      configured: false,
      reachable: false,
      operational: false,
      mode: "unconfigured",
      detail: "Demo store active",
    },
    llm_provider: {
      configured: false,
      reachable: false,
      operational: false,
      provider: "none",
      detail: "Demo mode",
    },
  },
  timestamp: new Date().toISOString(),
};

describe("ProofStack AI Phase 2 Frontend", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders the product landing page and Navbar links", () => {
    render(<HomePage />);
    expect(
      screen.getByText(
        "From AI-generated answers to evidence-backed intelligence.",
      ),
    ).toBeInTheDocument();

    render(<Navbar />);
    expect(screen.getByRole("link", { name: "Overview" })).toHaveAttribute(
      "href",
      "/",
    );
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute(
      "href",
      "/dashboard",
    );
    expect(
      screen.getByRole("link", { name: "Research Workspace" }),
    ).toHaveAttribute("href", "/research");
  });

  it("renders dashboard with persisted session list and system status", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(SYSTEM_STATUS_MOCK), { status: 200 }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [
              {
                id: "sess-1",
                workspace_id: "dev-workspace",
                title: "Urban Air Pollution Study",
                original_task: "Analyze urban air pollution mitigation.",
                normalized_task: "Analyze urban air pollution mitigation.",
                description: null,
                status: "completed",
                execution_mode: "demo",
                irys_blackboard_id: "demo-1234",
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                started_at: null,
                completed_at: null,
                archived_at: null,
                error_code: null,
                error_message: null,
                source_count: 2,
                execution_count: 1,
              },
            ],
            total: 1,
            limit: 20,
            offset: 0,
          }),
          { status: 200 },
        ),
      );

    render(<DashboardPage />);
    expect(
      await screen.findByText("Urban Air Pollution Study"),
    ).toBeInTheDocument();
    expect(screen.getByText("Mode: demo")).toBeInTheDocument();
  });

  it("renders error banner when backend is unreachable on dashboard", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(
      new Error("Connection refused"),
    );

    render(<DashboardPage />);
    expect(
      await screen.findByText("Backend API unreachable"),
    ).toBeInTheDocument();
  });

  it("creates a research session and displays evidence, contradictions, and blackboard tabs", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    // initial listSessions
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }), {
        status: 200,
      }),
    );

    render(<ResearchWorkspacePage />);
    const input = screen.getByLabelText("New Research Session");
    const button = screen.getByRole("button", { name: /Create Session/i });

    expect(button).toBeDisabled();
    fireEvent.change(input, {
      target: {
        value:
          "Analyse urban air pollution risks and city-level mitigation strategies.",
      },
    });
    expect(button).not.toBeDisabled();

    const createdSession = {
      id: "sess-e2e",
      workspace_id: "dev-workspace",
      title: "Analyse urban air pollution",
      original_task:
        "Analyse urban air pollution risks and city-level mitigation strategies.",
      normalized_task:
        "Analyse urban air pollution risks and city-level mitigation strategies.",
      description: null,
      status: "draft",
      execution_mode: "demo",
      irys_blackboard_id: "demo-abcd",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      started_at: null,
      completed_at: null,
      archived_at: null,
      error_code: null,
      error_message: null,
      source_count: 1,
      execution_count: 0,
    };

    // createSession, listSessions, and 8 refreshSessionData calls
    fetchMock
      .mockResolvedValueOnce(
        new Response(JSON.stringify(createdSession), { status: 201 }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [createdSession],
            total: 1,
            limit: 20,
            offset: 0,
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(createdSession), { status: 200 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "ev-1",
              session_id: "sess-e2e",
              source_id: "src-1",
              source_filename: "brief.txt",
              evidence_type: "extracted_passage",
              text: "PM2.5 increases cardiovascular risk.",
              page_number: 1,
              section_reference: "Page 1",
              content_hash: "abcdef123456",
              extraction_method: "txt_utf8",
              confidence: 0.9,
              created_at: new Date().toISOString(),
            },
          ]),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "con-1",
              session_id: "sess-e2e",
              execution_id: "exe-1",
              evidence_a_id: "ev-1",
              evidence_b_id: "ev-2",
              reason: "Conflicting suburban PM2.5 trend.",
              temporal_or_scope_note: "12-month vs 36-month window",
              status: "unresolved",
              created_at: new Date().toISOString(),
            },
          ]),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            blackboard_id: "demo-abcd",
            task: createdSession.original_task,
            mode: "demo",
            entry_count: 1,
            open_signal_count: 0,
            disputed_count: 0,
            entries: [
              {
                id: "e1",
                type: "strategy",
                app_type: "task_decomposition",
                label: "Plan",
                content: "Objectives decomposed.",
                confidence: 0.9,
                status: "active",
                source: null,
                tags: [],
              },
            ],
            signals: [],
            persistence_note: "Local JSON persistence.",
          }),
          { status: 200 },
        ),
      );

    fireEvent.click(button);

    await waitFor(() => {
      expect(screen.getByText("Run Research")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Evidence \(1\)/i }));
    expect(
      await screen.findByText("PM2.5 increases cardiovascular risk."),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: /Conflicts & Gaps \(1\)/i }),
    );
    expect(
      await screen.findByText("Conflicting suburban PM2.5 trend."),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Irys Blackboard/i }));
    expect(await screen.findByText("ID: demo-abcd")).toBeInTheDocument();
  });

  it("renders Knowledge Graph page with nodes, filters, and accessible table fallback", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            items: [
              {
                id: "sess-kg",
                workspace_id: "dev-workspace",
                title: "KG Session",
                original_task: "Explore graph.",
                normalized_task: "Explore graph.",
                description: null,
                status: "completed",
                execution_mode: "demo",
                irys_blackboard_id: "demo-kg",
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                started_at: null,
                completed_at: null,
                archived_at: null,
                error_code: null,
                error_message: null,
                source_count: 1,
                execution_count: 1,
              },
            ],
            total: 1,
            limit: 20,
            offset: 0,
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            session_id: "sess-kg",
            workspace_id: "dev-workspace",
            nodes: [
              {
                id: "n1",
                workspace_id: "dev-workspace",
                research_session_id: "sess-kg",
                node_type: "source",
                entity_key: "dev-workspace:source:s1",
                label: "brief.txt",
                description: "Source document",
                properties: null,
                source_entity_id: "s1",
                content_hash: "abc",
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                archived_at: null,
              },
            ],
            edges: [],
            node_count: 1,
            edge_count: 0,
            limit: 100,
            offset: 0,
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));

    render(<KnowledgeGraphPage />);
    expect(
      await screen.findByText("Showing 1 of 1 nodes • 0 of 0 edges"),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Accessible Table/i }));
    expect(await screen.findByText("brief.txt")).toBeInTheDocument();
  });

  it("supports node/edge selection, candidate review, empty state, and API error recovery on Knowledge Graph", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    const sessionItem = {
      id: "sess-kg-2",
      workspace_id: "dev-workspace",
      title: "KG Interaction Session",
      original_task: "Explore nodes and edges.",
      normalized_task: "Explore nodes and edges.",
      description: null,
      status: "completed",
      execution_mode: "demo",
      irys_blackboard_id: "demo-kg2",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      started_at: null,
      completed_at: null,
      archived_at: null,
      error_code: null,
      error_message: null,
      source_count: 1,
      execution_count: 1,
    };

    const graphPayload = {
      session_id: "sess-kg-2",
      workspace_id: "dev-workspace",
      nodes: [
        {
          id: "n-src",
          workspace_id: "dev-workspace",
          research_session_id: "sess-kg-2",
          node_type: "source",
          entity_key: "dev-workspace:source:s1",
          label: "air_brief.txt",
          description: "Air quality source",
          properties: null,
          source_entity_id: "s1",
          content_hash: "abc",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          archived_at: null,
        },
        {
          id: "n-clm",
          workspace_id: "dev-workspace",
          research_session_id: "sess-kg-2",
          node_type: "claim",
          entity_key: "dev-workspace:claim:c1",
          label: "LEZ lowers NO2",
          description: "Claim text",
          properties: null,
          source_entity_id: "c1",
          content_hash: "def",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          archived_at: null,
        },
      ],
      edges: [
        {
          id: "e-1",
          workspace_id: "dev-workspace",
          research_session_id: "sess-kg-2",
          source_node_id: "n-src",
          target_node_id: "n-clm",
          relationship_type: "SUPPORTS",
          description: "Evidence supports claim.",
          properties: null,
          confidence: 0.85,
          provenance: null,
          discovery_method: "deterministic",
          review_status: "not_required",
          created_at: new Date().toISOString(),
          updated_at: new Date().toISOString(),
          reviewed_at: null,
          reviewed_by: null,
        },
      ],
      node_count: 2,
      edge_count: 1,
      limit: 100,
      offset: 0,
    };

    const candidatesPayload = [
      {
        id: "cand-1",
        source_node_id: "n-src",
        target_node_id: "n-clm",
        proposed_relationship_type: "SIMILAR_TO",
        explanation: "High keyword overlap.",
        confidence: 0.72,
        discovery_method: "deterministic",
        review_status: "pending",
        reviewed_by: null,
        rejection_reason: null,
        created_at: new Date().toISOString(),
      },
    ];

    fetchMock
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ items: [sessionItem], total: 1, limit: 20, offset: 0 }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(graphPayload), { status: 200 }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify(candidatesPayload), { status: 200 }),
      )
      // Accept review + reload
      .mockResolvedValueOnce(new Response(JSON.stringify({}), { status: 200 }))
      .mockResolvedValueOnce(
        new Response(JSON.stringify(graphPayload), { status: 200 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));

    render(<KnowledgeGraphPage />);

    // Switch to Accessible Table and select a node + edge to verify detail panels
    fireEvent.click(await screen.findByRole("button", { name: /Accessible Table/i }));
    const nodeCells = await screen.findAllByText("air_brief.txt");
    fireEvent.click(nodeCells[0]);
    expect(await screen.findByLabelText("Node Detail Panel")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("cell", { name: "SUPPORTS" }));
    expect(await screen.findByLabelText("Edge Detail Panel")).toBeInTheDocument();
    expect(screen.getByText("Evidence supports claim.")).toBeInTheDocument();

    // Accept pending candidate
    fireEvent.click(screen.getByRole("button", { name: /Accept/i }));
    expect(
      await screen.findByText("Pending Relationship Review (0)"),
    ).toBeInTheDocument();
  });

  it("renders dashboard intelligence metrics from backend", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(SYSTEM_STATUS_MOCK), { status: 200 }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ items: [], total: 0, limit: 20, offset: 0 }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            workspace_id: "dev-workspace",
            total_sessions: 2,
            total_sources: 3,
            total_evidence: 7,
            total_claims: 4,
            supported_claims: 2,
            contested_claims: 1,
            contradicted_claims: 0,
            claims_requiring_review: 1,
            open_research_gaps: 2,
            detected_contradictions: 1,
            kg_nodes: 15,
            kg_edges: 18,
            pending_relationship_candidates: 1,
            active_recommendations: 3,
            identified_topics: 4,
          }),
          { status: 200 },
        ),
      );

    render(<DashboardPage />);
    expect(await screen.findByText("15 Nodes • 18 Edges")).toBeInTheDocument();
    expect(screen.getByText("4 Claims (2 supported)")).toBeInTheDocument();
    expect(screen.getByText("4 Topics • 2 Open Gaps")).toBeInTheDocument();
  });

  it("renders research run detail page with manifest and report export", async () => {
    const manifestMock = {
      run: {
        id: "run-123",
        workspace_id: "dev-workspace",
        research_session_id: "sess-1",
        execution_id: "exe-1",
        run_number: 1,
        status: "completed",
        execution_mode: "demo",
        initiated_by: "dev-workspace",
        configuration_snapshot: {},
        agent_configuration_snapshot: {},
        provider_configuration_snapshot: {},
        source_manifest: [
          {
            source_id: "src-1",
            filename: "brief.txt",
            sha256_checksum: "abcdef1234567890abcdef1234567890",
          },
        ],
        execution_summary: "Run completed.",
        result_manifest: {},
        error_summary: null,
        duration_ms: 42,
        schema_version: "1.0",
        reproducibility_status: "exact_replay",
        reproduced_from_run_id: null,
        started_at: null,
        completed_at: null,
        failed_at: null,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      },
      reproducibility_notes: ["Deterministic demo mode supports exact replay."],
      exact_reproduction_possible: true,
      caveats: [],
    };

    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(JSON.stringify(manifestMock), { status: 200 }),
      )
      .mockResolvedValueOnce(new Response(JSON.stringify([]), { status: 200 }));

    render(<ResearchRunDetailPage />);
    expect(await screen.findByText("Research Run #1")).toBeInTheDocument();
    expect(screen.getByText("exact_replay")).toBeInTheDocument();
    expect(screen.getByText("brief.txt")).toBeInTheDocument();
    expect(
      await screen.findByRole("button", { name: /Reproduce Run/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Generate Report/i }),
    ).toBeInTheDocument();
  });

  it("renders error state when research run manifest fails to load", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Research run not found." }), {
        status: 404,
      }),
    );

    render(<ResearchRunDetailPage />);
    expect(
      await screen.findByText("Research run not found."),
    ).toBeInTheDocument();
  });

  it("supports guest demo entry in Navbar", async () => {
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(new Response("Unauthorized", { status: 401 }))
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            access_token: "tok",
            token_type: "bearer",
            user_id: "u-guest",
            workspace_id: "guest-abc123",
            display_name: "Guest abc",
            is_guest: true,
            expires_at: new Date().toISOString(),
          }),
          { status: 201 },
        ),
      );

    render(<Navbar />);
    const btn = await screen.findByRole("button", { name: /Enter Demo/i });
    fireEvent.click(btn);
    expect(await screen.findByText("Guest: guest-abc123")).toBeInTheDocument();
  });

  it("renders IrysProvenancePanel status, preview, and UPLOAD_OUTCOME_UNKNOWN recovery warning", async () => {
    const hash = "a".repeat(64);
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            enabled: false,
            configured: false,
            sdk_available: true,
            wallet_configured: false,
            rpc_configured: true,
            wallet_status: "BLOCKED_WALLET_NOT_CONFIGURED",
            funding_status: "BLOCKED_WALLET_NOT_CONFIGURED",
            network: "devnet",
            token: "ethereum",
            gateway_url: "https://gateway.irys.xyz",
            mainnet_allowed: false,
            is_mock: false,
            status: "DISABLED",
            detail: "Irys Datachain uploads are disabled (IRYS_ENABLED=false).",
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            research_run_id: "run-123",
            artifact_type: "research_execution_manifest",
            schema_version: "2.0",
            mime_type: "application/json",
            content_size: 256,
            content_hash: hash,
            sanitization_status: "sanitized",
            public_disclosure_warning: "Only sanitized metadata is disclosed.",
            network: "devnet",
            irys_status: "DISABLED",
            manifest_preview: { schema_version: "2.0" },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "art-1",
              research_run_id: "run-123",
              artifact_type: "research_execution_manifest",
              schema_version: "2.0",
              content_hash: hash,
              content_size: 256,
              mime_type: "application/json",
              sanitization_status: "sanitized",
              upload_status: "UPLOAD_OUTCOME_UNKNOWN",
              verification_status: "NOT_VERIFIED",
              approved_by: "u-1",
              approved_at: new Date().toISOString(),
              created_at: new Date().toISOString(),
              transactions: [
                {
                  id: "tx-1",
                  artifact_id: "art-1",
                  network: "devnet",
                  token: "ethereum",
                  transaction_id: null,
                  uploader_address: null,
                  gateway_url: null,
                  is_mock: false,
                  readback_at: null,
                  verified_hash: null,
                  verification_result: "OUTCOME_UNKNOWN",
                  failure_code: "upload_outcome_unknown",
                  failure_message: "Timed out after submission.",
                  created_at: new Date().toISOString(),
                },
              ],
            },
          ]),
          { status: 200 },
        ),
      );

    render(<IrysProvenancePanel runId="run-123" />);
    expect(await screen.findByText("Irys: DISABLED")).toBeInTheDocument();
    expect(
      await screen.findByText(/RPC Configured • BLOCKED_WALLET_NOT_CONFIGURED/i),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Upload Outcome Unknown — Safe Recovery Required"),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Recorded \(UPLOAD_OUTCOME_UNKNOWN\)/i }),
    ).toBeDisabled();
  });

  it("renders IrysProvenancePanel funding estimate and VERIFIED artifact state", async () => {
    const hash = "b".repeat(64);
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            enabled: true,
            configured: true,
            sdk_available: true,
            wallet_configured: true,
            rpc_configured: true,
            wallet_status: "READY",
            funding_status: "INSUFFICIENT_IRYS_BALANCE",
            network: "devnet",
            token: "ethereum",
            gateway_url: "https://gateway.irys.xyz",
            mainnet_allowed: false,
            is_mock: false,
            status: "READY",
            detail: "Ready for Irys devnet uploads.",
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            research_run_id: "run-123",
            artifact_type: "research_execution_manifest",
            schema_version: "2.0",
            mime_type: "application/json",
            content_size: 256,
            content_hash: hash,
            sanitization_status: "sanitized",
            public_disclosure_warning: "Only sanitized metadata is disclosed.",
            network: "devnet",
            irys_status: "READY",
            manifest_preview: { schema_version: "2.0" },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify([
            {
              id: "art-v",
              research_run_id: "run-123",
              artifact_type: "research_execution_manifest",
              schema_version: "2.0",
              content_hash: hash,
              content_size: 256,
              mime_type: "application/json",
              sanitization_status: "sanitized",
              upload_status: "VERIFIED",
              verification_status: "VERIFIED",
              approved_by: "u-1",
              approved_at: new Date().toISOString(),
              created_at: new Date().toISOString(),
              transactions: [
                {
                  id: "tx-v",
                  artifact_id: "art-v",
                  network: "devnet",
                  token: "ethereum",
                  transaction_id: "real-tx-id-12345",
                  uploader_address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
                  gateway_url: "https://gateway.irys.xyz/real-tx-id-12345",
                  is_mock: false,
                  readback_at: new Date().toISOString(),
                  verified_hash: hash,
                  verification_result: "VERIFIED",
                  failure_code: null,
                  failure_message: null,
                  created_at: new Date().toISOString(),
                },
              ],
            },
          ]),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            network: "devnet",
            token: "ethereum",
            bundler_url: "https://devnet.irys.xyz",
            payload_bytes: 256,
            price_atomic: "1000",
            balance_atomic: "200",
            sufficient: false,
            funding_required_atomic: "800",
            funding_status: "INSUFFICIENT_IRYS_BALANCE",
            wallet_configured: true,
            address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
            detail: "Price=1000 atomic; status=INSUFFICIENT_IRYS_BALANCE.",
            transaction_submitted: false,
          }),
          { status: 200 },
        ),
      );

    render(<IrysProvenancePanel runId="run-123" />);
    expect(await screen.findByText(/Est\. 1000 wei/i)).toBeInTheDocument();
    expect(await screen.findByText(/Shortfall 800 wei/i)).toBeInTheDocument();
    expect(await screen.findByText("real-tx-id-12345")).toBeInTheDocument();
    expect(screen.getByText("VERIFIED")).toBeInTheDocument();
  });
});
