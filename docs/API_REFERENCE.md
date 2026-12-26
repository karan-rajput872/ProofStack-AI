# ProofStack AI — API Reference (`/api/v1`)

All protected endpoints require either an `Authorization: Bearer <jwt>` header or an `HttpOnly` `proofstack_session` cookie in `APP_ENV=production`.

| Group | Method & Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| **System** | `GET /api/v1/health` | Public | Liveness & active `execution_mode` |
| **System** | `GET /api/v1/health/ready` | Public | Readiness check (`503` if DB/storage/config fails in prod) |
| **System** | `GET /api/v1/system/status` | Public | Integration status across DB, S3, LLM, Irys |
| **Auth** | `POST /api/v1/auth/guest` | Public | Issue isolated `guest-*` workspace JWT + cookie |
| **Auth** | `POST /api/v1/auth/register` | Public | Register user (`scrypt` hash) + workspace JWT |
| **Auth** | `POST /api/v1/auth/login` | Public | Authenticate user + issue JWT + cookie |
| **Auth** | `POST /api/v1/auth/logout` | Optional | Revoke `auth_sessions` token & clear cookie |
| **Auth** | `GET /api/v1/auth/me` | Required (prod) | Inspect current `Principal` (`workspace_id`, `is_guest`) |
| **Sessions** | `GET/POST /api/v1/research-sessions` | Workspace | List or create research sessions |
| **Sessions** | `GET /api/v1/research-sessions/{id}` | Workspace | Fetch session detail |
| **Sessions** | `POST /api/v1/research-sessions/{id}/archive` | Workspace | Archive session |
| **Sessions** | `GET /api/v1/research-sessions/{id}/blackboard` | Workspace | Read persisted Blackboard state |
| **Sources** | `POST /api/v1/research-sessions/{id}/sources/upload` | Workspace | Upload PDF/DOCX/TXT/CSV to storage + extract text |
| **Sources** | `GET /api/v1/research-sessions/{id}/sources` | Workspace | List sources |
| **Sources** | `POST /api/v1/sources/{id}/verify` | Workspace | Verify source URL/provenance (SSRF-guarded) |
| **Executions** | `POST /api/v1/research-sessions/{id}/executions` | Workspace | Start 6-agent execution (`202 Accepted` when async) |
| **Executions** | `GET /api/v1/executions/{id}` | Workspace | Poll execution & per-agent status |
| **Executions** | `GET /api/v1/executions/{id}/events` | Workspace | List persisted execution events |
| **Runs & Reports** | `GET /api/v1/research-sessions/{id}/runs` | Workspace | List immutable `ResearchRun` records |
| **Runs & Reports** | `GET /api/v1/research-runs/{id}/manifest` | Workspace | Read secret-redacted reproducibility manifest |
| **Runs & Reports** | `POST /api/v1/research-runs/{id}/reproduce` | Workspace | Reproduce run from recorded manifest |
| **Runs & Reports** | `POST /api/v1/research-runs/{id}/reports` | Workspace | Generate Markdown, PDF, or DOCX report |
| **Runs & Reports** | `GET /api/v1/reports/{id}/download` | Workspace | Download stored report with `X-Content-SHA256` |
| **Knowledge Graph** | `POST /api/v1/research-sessions/{id}/knowledge-graph/sync` | Workspace | Synchronize `kg_nodes` & `kg_edges` |
| **Knowledge Graph** | `GET /api/v1/research-sessions/{id}/knowledge-graph` | Workspace | Query filtered graph nodes/edges |
| **Intelligence** | `POST /api/v1/research-sessions/{id}/relationships/discover` | Workspace | Run deterministic + candidate discovery |
| **Intelligence** | `GET /api/v1/intelligence/dashboard` | Workspace | Workspace-scoped intelligence summary |
| **Irys** | `GET /api/v1/irys/status` | Workspace | Read-only Irys readiness & safety lock status |
| **Irys** | `GET /api/v1/irys/runs/{id}/preview` | Workspace | Preview sanitized manifest v2.0 + SHA-256 |
| **Irys** | `POST /api/v1/irys/runs/{id}/upload` | Workspace | Explicitly gated upload (disabled when `IRYS_ENABLED=false`) |
