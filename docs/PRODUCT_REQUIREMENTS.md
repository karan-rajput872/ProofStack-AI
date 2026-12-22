# ProofStack AI — Product Requirements Document (PRD)

**Tagline:** *From AI-generated answers to evidence-backed intelligence.*
**Competition:** IRYS Presents Prove & Build — Hack2Skill (Challenge 02: Open-Source Engineering & Building)
**Phase:** Phase 1 (Foundation & Discovery)

---

## 1. Product Overview

ProofStack AI is an evidence-first autonomous research workspace that coordinates specialized AI agents around a persistent shared **Blackboard** (powered by the Irys Stateful Swarms architecture). Rather than producing ephemeral, unverifiable chat responses, ProofStack AI decomposes complex research questions, tracks source provenance for every claim, surfaces contradictions across sources, and produces reproducible, auditable research reports.

## 2. Problem Statement

Current AI research workflows suffer from seven structural limitations:
1. **Unsupported claims:** AI-generated answers frequently hallucinate or misrepresent sources.
2. **Fragmented workflows:** Research is scattered across chat threads, PDFs, spreadsheets, and browser tabs.
3. **Context loss:** Multi-agent or multi-session workflows lose intermediate reasoning when sessions end.
4. **Hidden contradictions:** Conflicting facts across documents or web sources go undetected.
5. **Opaque reasoning:** Users cannot trace how a final conclusion was derived from raw evidence.
6. **Missing provenance:** Claims lack structured links to originating documents, sections, and quotes.
7. **Wasted compute:** Repeating research from scratch wastes time, tokens, and money.

**Core Problem Statement:** Existing AI research workflows lack a unified, persistent, and inspectable environment for multi-agent collaboration, evidence provenance, contradiction analysis, and reproducible reporting.

## 3. Proposed Solution

ProofStack AI provides a unified web workspace backed by a FastAPI orchestration service and Irys Stateful Swarms blackboard state:
1. User submits a research task (and optional source documents).
2. System decomposes the task into targeted research signals.
3. Specialized agents investigate distinct angles and write typed entries (`observation`, `analysis`, `calculation`, `gap`) to the shared blackboard.
4. Every finding is linked to its originating source, section, and evidence snippet.
5. Contradictions and unanswered questions are automatically flagged as `disputed` entries or open `signals`.
6. Convergence checks gate report generation until critical gaps are resolved.
7. Research state persists across sessions for follow-up queries and reproducible auditing.

## 4. Target Users

- **Students & Academic Researchers:** Literature synthesis, citation verification, and contradiction spotting.
- **Business Analysts:** Competitive intelligence, financial filing comparisons, and market sizing.
- **Startup Founders:** Rapid due diligence, market entry research, and investor memo preparation.
- **Market Researchers:** Cross-source trend synthesis and discrepancy tracking.
- **Technical Research Teams:** Architecture comparisons, RFC/security audits, and benchmark synthesis.
- **Document-Heavy Professionals:** Legal, compliance, and policy analysts comparing multi-document corpora.

## 5. Primary User Personas

| Persona | Goal | Core Pain Point |
|---|---|---|
| **Aarav (Startup Founder)** | Evaluate a new market (e.g., Indian EV charging infrastructure) before pitching investors. | Generic AI summaries invent numbers or hide conflicting industry reports. |
| **Maya (Policy / Legal Analyst)** | Compare a draft agreement against a term sheet and compliance guidelines. | Manual cross-referencing across 50+ pages misses subtle deviations. |
| **Dr. Chen (Technical Researcher)** | Synthesize findings across 15+ technical papers and RFCs. | Context windows overflow; follow-up questions require re-uploading everything. |

## 6. Major Pain Points Addressed

- Inability to verify *which* document and section supports a specific AI claim.
- Silent overwriting of conflicting facts without alerting the user.
- Starting from zero tokens/context on every new research session.

## 7. Core Value Proposition

- **Inspectable Intelligence:** Every claim is a graph node linked to source evidence, confidence, and supporting/contradicting entries.
- **Persistent Analytical State:** Research accumulates on a blackboard across sessions instead of vanishing after one prompt.
- **Deterministic Quality Gates:** Convergence and contradiction checks prevent premature, incomplete reports.

## 8. Main User Journeys

### Journey 1: Market Entry Research (Startup Founder)
A startup founder requests an analysis of the Indian EV charging market, including regulatory incentives, grid constraints, and competitive landscape. ProofStack AI decomposes the request into signals, investigates public policy documents and industry reports, records source-grounded observations, flags conflicting growth forecasts between sources as `disputed`, and produces a traceable report whose underlying blackboard can be queried in future sessions.

### Journey 2: Multi-Document Deviation Audit (Analyst)
An analyst uploads a commitment letter and a draft credit agreement and asks ProofStack AI to identify material deviations. Specialized agents index sections, extract covenant and fee terms with exact section citations, cross-reference matching clauses, and surface discrepancies with confidence scores and side-by-side evidence.

### Journey 3: Iterative Technical Literature Review (Researcher)
A technical researcher submits an architectural comparison question across multiple RFCs and benchmark papers. After reviewing the initial blackboard and open gaps, the researcher adds a new document in a follow-up session; ProofStack AI reuses existing blackboard state and only investigates the newly affected signals.

## 9. Planned Product Features (Full Roadmap)

- Research workspace & task submission
- Multi-agent orchestration
- Persistent shared blackboard
- Multi-format document ingestion (PDF, DOCX, XLSX, PPTX, TXT/MD)
- Evidence extraction & source provenance
- Contradiction detection & confidence decay
- Claim verification & convergence gating
- Research progress timeline
- Interactive knowledge graph
- Traceable report generation (Markdown / HTML / JSON)
- Historical research sessions & reproducible task execution

## 10. Functional Requirements

- **FR-1 (Phase 1):** Expose backend health, API health, and truthful system status endpoints.
- **FR-2 (Phase 1):** Provide frontend landing, dashboard, and research workspace shell routes.
- **FR-3 (Phase 1):** Enforce strict separation between live execution mode and deterministic demo mode.
- **FR-4 (Phase 2+):** Accept research tasks and document uploads via FastAPI and persist session metadata in PostgreSQL.
- **FR-5 (Phase 2+):** Execute Irys Stateful Swarms blackboard workflows and stream progress to the UI.
- **FR-6 (Phase 2+):** Render interactive evidence chains, contradiction flags, and downloadable reports.

## 11. Non-Functional Requirements

- **Reliability:** Graceful degradation when external LLM keys or PostgreSQL are not yet configured.
- **Security:** No hardcoded secrets, strict CORS origin allowlists, input validation via Pydantic, no internal path leakage.
- **Maintainability:** Clear modular boundaries (Presentation, API, Orchestration, Stateful Intelligence, Evidence, Persistence, Reporting).
- **Accessibility & UX:** Dark-first high-contrast UI, responsive layout, zero fabricated metrics.

## 12. Out-of-Scope for Phase 1

- Live LLM agent execution and autonomous web scraping.
- Document upload parsing pipeline and live PostgreSQL migrations.
- Interactive knowledge graph rendering and PDF/DOCX report export.
- User authentication / OAuth and multi-tenant billing.
- On-chain Irys datachain transactions.

## 13. Risks and Assumptions

- **Risk:** `irys-stateful-swarms` requires Python `>=3.12,<3.14` and LLM API keys for live swarm runs. *Mitigation:* Use `uv` to manage Python 3.12+ environments and support deterministic demo mode in Phase 1.
- **Risk:** Confusing local JSON blackboard persistence with blockchain storage. *Mitigation:* Explicitly document local JSON vs. PostgreSQL vs. optional future Irys datachain anchoring.

## 14. Success Metrics

- **Phase 1:** 100% passing backend Pytest suite, clean TypeScript/Next.js production build, zero exposed secrets, and complete architectural documentation.
- **Phase 2+:** End-to-end research task execution with verifiable source citations, contradiction detection rate, and session resumption accuracy.

## 15. Hackathon Judging Alignment

- **Challenge 02 (Open-Source Engineering & Building):** Clean, reproducible monorepo with MIT-compatible attribution, thorough documentation, automated tests, and genuine architectural integration of `irys-stateful-swarms` rather than superficial branding.
