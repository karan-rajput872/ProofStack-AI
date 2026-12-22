# Workstream 16 — Judge Demo Script

**Demo Mode:** Deterministic Demo Mode (`EXECUTION_MODE=demo`) — honestly labelled as deterministic fallback when live LLM keys are absent.

## 1. Live Walkthrough Steps
1. Open `/` → click **Enter Demo** (creates isolated guest workspace).
2. Open **Dashboard** (`/dashboard`) to inspect workspace overview.
3. Open **Research Workspace** (`/research`) → create session (`Urban LEZ Evidence Audit`).
4. Upload `samples/urban_air_pollution_brief.txt` and `samples/urban_lez_conflict_study.txt`.
5. Click **Run Research** → observe 6-agent execution, Evidence, Contradictions, Research Gaps, and Irys Blackboard tabs.
6. Open **Knowledge Graph** (`/knowledge-graph`) → inspect nodes, edges, filters, and accessible table fallback.
7. Open **Run #1** (`/research-runs/<id>`) → verify source SHA-256 manifest, generate Markdown/PDF/DOCX reports, and download with verified `X-Content-SHA256`.
8. Click **Log out** → confirm guest session is cleared.
