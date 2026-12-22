# Phase 9J Performance & Concurrency — ProofStack AI
- **Concurrency:** 4 parallel guest creations (`ThreadPoolExecutor`) yield 4 isolated workspaces (`test_concurrent_guest_creation_and_request_id_propagation`).
- **Timeouts & Bounds:** SSRF streaming capped at `2 MB` (`5.0s` timeout), MCP stdio calls bounded (`20.0s`), LLM HTTP requests bounded, and DB pooling configured for Neon (`pool_size=5`, `max_overflow=10`, `pool_recycle=300`).
- **Frontend Build:** `next build` (`Next.js 16.5.3 Turbopack`) compiled in `9.2s`; Knowledge Graph route uses ReactFlow lazy/client rendering (`199 kB` First Load JS) and `/dashboard`, `/research`, `/research-runs/[runId]` are `111–114 kB`.
