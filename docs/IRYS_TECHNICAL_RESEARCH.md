# Irys Stateful Swarms — Technical Research Findings

**Repository Inspected:** `https://github.com/dl1683/irys-stateful-swarms`
**Hackathon Reference:** `https://hack2skill.com/event/irys_hackathon/` (IRYS Presents Prove & Build — Challenge 02: Open-Source Engineering & Building)
**License:** MIT License (Copyright © 2026 Devansh)

---

## 1. Executive Summary of Findings

`irys-stateful-swarms` is an open-source multi-agent coordination and persistent blackboard reasoning system written in Python (`>=3.12,<3.14`) alongside a companion TypeScript MCP server (`@iqidis/blackboard-mcp`). Instead of stateless single-turn LLM calls that re-read documents from scratch, specialized workers read source material once, write typed, provenance-backed entries to a shared **Blackboard**, raise and resolve **Signals** (questions/gaps), track contradictions with confidence decay, and gate final synthesis behind deterministic and adversarial **Convergence** checks.

> **Critical Persistence Clarification:** Neither the Python `irys-state` MCP server nor the TypeScript `@iqidis/blackboard-mcp` server writes to a blockchain, cloud database, or the Irys datachain network. Both persist state **locally as JSON files** on the filesystem. Any on-chain/datachain anchoring or PostgreSQL persistence in ProofStack AI must be explicitly designed and integrated as a separate application layer.

---

## 2. Repository Structure & Packaging

Top-level layout inspected from `dl1683/irys-stateful-swarms`:

- `src/swarm/` — Core stateful swarm engine: `models.py`, `blackboard.py`, `orchestrator.py`, `worker_dispatch.py`, `convergence.py`, `seed.py`, `curation.py`, `verification.py`, `source_claims.py`, `source_custody.py`, `synthesis.py`, `synthesis_packet.py`, `section_index.py`, `web_search.py`, etc.
- `src/loop/` — Alternative execution loop (`SWARM_ARCH=loop`): `actions.py`, `control.py`, `funnel.py`, `hydration.py`, `llm.py`, `resolution.py`, `state.py`, `synthesis.py`, `triage.py`.
- `src/ingestion/` — Document readers for `.txt`, `.md`, `.json`, `.docx`, `.xlsx`, `.pptx`, `.pdf`, `.eml` with lazy loading (`LAZY_THRESHOLD = 50`).
- `src/providers/` — LLM provider adapters: `gemini.py`, `anthropic.py`, `openai.py`, `rotating.py`.
- `src/cli.py` & `src/runner.py` — CLI entrypoints (`irys`, `irys-stateful-swarms`) and single-task runner (`run_single_task`).
- `src/mcp_server.py` — Python FastMCP server (`irys-state`, 14 tools).
- `packages/blackboard-mcp/` — TypeScript/Node.js MCP server (`@iqidis/blackboard-mcp` v0.2.4, 14 tools, Zod-validated, self-contained HTML graph export).
- `tests/` — 38 Pytest test suites covering claim integrity, provenance, signal closure, convergence, MCP server, and ingestion.
- `examples/` & `demo/` — Worked blackboard iteration snapshots (`blackboard_iter_*.json`) and HTML graph exports.

### Installation & Runtime Requirements
- **Python:** `>=3.12,<3.14` (per `pyproject.toml`).
- **Core Python Dependencies:** `google-genai>=1.0.0`, `anthropic>=0.40.0`, `openai>=1.50.0`, `pdfplumber>=0.10.0`, `openpyxl>=3.1.0`, `markitdown>=0.1.0`, `python-docx>=1.1.0`, `python-pptx>=0.6.23`, `duckduckgo-search>=7.0.0`, `httpx>=0.27.0`, `trafilatura>=2.0.0`, `pandas>=2.0.0`, `pytest>=8.0.0`, `mcp>=1.0.0`.
- **Node.js (for `@iqidis/blackboard-mcp`):** Node `>=18`, `@modelcontextprotocol/sdk`, `zod`.

---

## 3. Core Architecture & Data Models

### 3.1 Entry & Signal Models (`src/swarm/models.py`)
- **Entry (`e1`, `e2`, ...):**
  - `type`: `observation`, `analysis`, `calculation`, `strategy`, `gap`.
  - `content`: Concise finding text.
  - `source` (`EntrySource`): `{ document, section, evidence }` linking back to exact source material.
  - `epistemic` (`EpistemicStatus`): `{ classification, source_credibility, motivation, neutral_restatement }`.
  - `created_by` (`WorkerRecord`): `{ worker_id, description, iteration }`.
  - `confidence` (`float`), `verified` (`bool | None`), `status` (`active`, `disputed`, etc.).
  - Graph edges: `supports_entries`, `contradicts_entries`, `supersedes_entries`, `opens_questions`, `addresses_signals`.
- **Signal (`s1`, `s2`, ...):**
  - `type`: `question`, `convergence_gap`, etc.
  - `priority`: `low`, `medium`, `high`, `critical`.
  - `status`: `open`, `addressed`, `expired`.
  - Deduplication via trigram Jaccard similarity (`>= 0.5` in `signals_similar()`).

### 3.2 Contradiction Detection & Confidence Propagation (`src/swarm/blackboard.py`)
- Adding an entry with `contradicts_entries` triggers `_propagate_effects(entry)`, marking contradicted entries as `disputed` and decaying confidence.
- `Blackboard.get_summary()` surfaces `disputed_entries` (`status == "disputed"` or `confidence < 0.4`), `open_signals`, `critical_signals`, `high_signals`, and `budget_used_pct()`.

### 3.3 Convergence & Supervisor Review (`src/swarm/convergence.py`)
`check_convergence()` enforces deterministic gates before an adversarial LLM check:
1. **Document read gate:** At least one document must be read (`read_status != "unread"`).
2. **Structural coverage gate:** Extracts at least 50% of expected numbered items when `structural_profile` specifies `numbered_items`.
3. **Critical signals gate:** Blocks convergence if any `critical` signal remains `open`.
4. **Adversarial model check:** Prompts a reviewer model to find reasons the analysis is *incomplete* and injects `convergence_gap` signals on rejection.

### 3.4 MCP Tool Surfaces (14 Tools Each)
- **Python `irys-state` (`src/mcp_server.py`):** `irys_start_analysis`, `irys_create_blackboard`, `irys_get_context`, `irys_add_entries`, `irys_add_signal`, `irys_get_state`, `irys_get_document_text`, `irys_search_documents`, `irys_set_iteration`, `irys_convergence_report`, `irys_synthesis_packet`, `irys_save_snapshot`, `irys_list_blackboards`, `irys_supported_formats`.
- **TypeScript `@iqidis/blackboard-mcp` (`packages/blackboard-mcp/src/index.ts`):** `bb_create`, `bb_add_document`, `bb_add_entries`, `bb_add_signal`, `bb_get_state`, `bb_mark_read`, `bb_search`, `bb_convergence`, `bb_synthesis`, `bb_iterate`, `bb_snapshot`, `bb_list`, `bb_diagram` (Mermaid), `bb_export` (self-contained HTML graph).

---

## 4. Capability Classification

### A. Verified Capabilities (Observed in Source Code)
- Local JSON-backed persistent blackboard (`state.json` + atomic `state.tmp` rename) in both Python and TypeScript MCP servers.
- Typed `Entry` and `Signal` schemas with provenance (`EntrySource`), epistemic metadata, and graph relationships (`supports`, `contradicts`, `supersedes`).
- Deterministic contradiction marking, confidence decay, signal deduplication, and convergence gating.
- Multi-format document ingestion (`.pdf`, `.docx`, `.xlsx`, `.pptx`, `.eml`, `.txt`, `.md`, `.json`) with lazy loading and section indexing.
- Web search integration via `duckduckgo-search` + `trafilatura` (no search API key required).
- Provider-agnostic `ModelCaller` protocol with Gemini, Anthropic, and OpenAI implementations.

### B. Capabilities Requiring Credentials
- Full autonomous swarm execution (`irys run`, `irys ask`, `run_swarm`) requires valid LLM API keys (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENAI_API_KEY`).
- Note: Core MCP blackboard tools (`irys-state` and `@iqidis/blackboard-mcp`) operate with **zero LLM API calls** when driven by an external host agent.

### C. Capabilities Requiring Additional Integration
- **Multi-user / PostgreSQL persistence:** `irys-stateful-swarms` stores state per-blackboard in local temp/workspace JSON files; ProofStack AI must bridge blackboard snapshots and metadata into PostgreSQL for durable user sessions.
- **Web application API & streaming:** `irys-stateful-swarms` is CLI/MCP-oriented (stdio transport for MCP, synchronous `run_single_task` for CLI). ProofStack AI's FastAPI backend must wrap or adapt this via a clean integration adapter.
- **Irys Datachain / On-chain provenance:** Not present in `dl1683/irys-stateful-swarms`. If on-chain anchoring is added in a later phase, it requires explicit Irys SDK/node integration and wallet configuration.

### D. Limitations Observed
- `irys-state` Python MCP defaults to `tempfile.gettempdir() / "irys-state"`, which is ephemeral across OS temp cleanups unless overridden.
- `run_single_task` expects a `task.json` + `documents` directory structure rather than an HTTP request payload.
- No built-in authentication, multi-tenancy, or REST/WebSocket API.

### E. Features ProofStack AI Must Implement
- FastAPI REST/SSE API layer for research tasks, session management, and system health.
- PostgreSQL-compatible persistence for users, research sessions, source references, and blackboard snapshots.
- Next.js dark-first research workspace UI (task submission, evidence panel, contradiction inspector, timeline, knowledge graph).
- Deterministic demo mode for offline/keyless evaluation without fabricating live AI execution.
- Clean `IrysAdapter` boundary supporting both subprocess/MCP and direct Python package integration once installed.

---

## 5. Licensing & Attribution

`dl1683/irys-stateful-swarms` is licensed under the **MIT License** (Copyright © 2026 Devansh). ProofStack AI must preserve MIT copyright and license notices for any directly reused or adapted code and clearly attribute the Irys Stateful Swarms architecture in documentation and UI credits.
