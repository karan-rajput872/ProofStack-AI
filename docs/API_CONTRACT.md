# ProofStack AI — API Contract (Phase 1)

**Base URL (Local Development):** `http://localhost:8000`
**API Prefix:** `/api/v1`
**Content-Type:** `application/json`

---

## 1. Endpoints Implemented in Phase 1

### `GET /health`
Basic liveness probe for load balancers and local startup checks.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "proofstack-ai-backend",
  "version": "0.1.0",
  "timestamp": "2026-12-20T17:10:00Z"
}
```

### `GET /api/v1/health`
API-scoped health endpoint confirming router and application readiness.

**Response `200 OK`:**
```json
{
  "status": "ok",
  "api_version": "v1",
  "execution_mode": "demo",
  "timestamp": "2026-12-20T17:10:00Z"
}
```

### `GET /api/v1/system/status`
Structured readiness report distinguishing between *running*, *configured*, *reachable*, and *operational* states. Never exposes secrets, credentials, or internal filesystem paths.

**Response `200 OK`:**
```json
{
  "service": {
    "name": "proofstack-ai-backend",
    "version": "0.1.0",
    "status": "running",
    "execution_mode": "demo"
  },
  "configuration": {
    "valid": true,
    "issues": []
  },
  "integrations": {
    "database": {
      "configured": false,
      "reachable": false,
      "operational": false,
      "engine": "postgresql",
      "detail": "DATABASE_URL not configured; using stateless Phase 1 mode."
    },
    "irys": {
      "configured": false,
      "reachable": false,
      "operational": false,
      "mode": "unconfigured",
      "detail": "irys-stateful-swarms package or MCP bridge not configured."
    },
    "llm_provider": {
      "configured": false,
      "reachable": false,
      "operational": false,
      "provider": "none",
      "detail": "No LLM API key configured; demo mode active."
    }
  },
  "timestamp": "2026-12-20T17:10:00Z"
}
```

---

## 2. Error Envelope

All `4xx` and `5xx` errors follow a consistent envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": []
  }
}
```

---

## 3. Phase 2 & Phase 3 Endpoints (Implemented)

- `POST / GET /api/v1/research-sessions`, `GET / PATCH /api/v1/research-sessions/{session_id}`, `POST .../archive`, `GET .../blackboard`
- `POST / GET /api/v1/research-sessions/{session_id}/sources`, `GET .../evidence`, `GET .../claims`, `GET .../contradictions`, `GET .../gaps`
- `POST / GET /api/v1/research-sessions/{session_id}/executions`, `GET /api/v1/executions/{execution_id}`, `GET .../events`, `GET .../results`, `POST .../cancel`
- `GET /api/v1/research-sessions/{session_id}/knowledge-graph`, `GET .../nodes/{node_id}`, `GET .../nodes/{node_id}/neighbours`, `GET .../edges/{edge_id}`, `POST .../knowledge-graph/sync`, `POST .../knowledge-graph/discover-relationships`
- `GET /api/v1/research-sessions/{session_id}/relationships`, `GET .../{candidate_id}`, `POST .../{candidate_id}/review`
- `GET /api/v1/research-sessions/{session_id}/claims/{claim_id}/intelligence`, `GET / POST .../assessments`, `POST .../review`
- `GET /api/v1/research-sessions/{session_id}/contradictions/intelligence`
- `GET /api/v1/research-sessions/{session_id}/topics`, `GET .../topics/{topic_id}`, `POST .../topics/discover`, `GET .../research-gaps`, `PATCH .../research-gaps/{gap_id}`
- `GET /api/v1/research-sessions/{session_id}/recommendations`, `POST .../recommendations/generate`, `PATCH .../recommendations/{id}`
- `GET /api/v1/research-sessions/{session_id}/timeline`, `GET .../coverage`, `GET /api/v1/research-intelligence/dashboard`

## Phase 4 Reproducibility, Source Verification & Reporting Endpoints
- `POST /api/v1/research-sessions/{session_id}/runs` — Create and execute a `ResearchRun` with immutable secret-redacted snapshots
- `GET /api/v1/research-sessions/{session_id}/runs`, `GET /api/v1/research-runs`, `GET /api/v1/research-runs/{run_id}` — Workspace-isolated run listing & detail
- `GET /api/v1/research-runs/{run_id}/manifest` — Reproducibility manifest, source checksum verification, and exact-replay caveats
- `POST /api/v1/research-runs/{run_id}/cancel`, `POST /api/v1/research-runs/{run_id}/reproduce` — Run cancellation and controlled reproduction
- `POST /api/v1/research-runs/compare` — Deterministic diff across two runs of the same session (`ResearchRunComparison`)
- `POST /api/v1/research-sessions/{session_id}/sources/url` — SSRF-safe external URL source registration
- `POST /api/v1/research-sessions/{session_id}/sources/{source_id}/verify`, `GET .../verifications`, `GET .../sources/verification-summary` — Versioned source verification and source-family clustering
- `POST /api/v1/research-runs/{run_id}/reports`, `GET /api/v1/research-runs/{run_id}/reports`, `GET /api/v1/research-sessions/{session_id}/reports` — Generate and list reports (`markdown`, `pdf`, `docx`)
- `GET /api/v1/reports/{report_id}`, `GET /api/v1/reports/{report_id}/download` — Authorized report metadata and file download with `X-Content-SHA256`

## Phase 5 Operational Readiness Endpoint
- `GET /api/v1/health/ready` — Readiness probe returning `200 OK` when storage & runtime configuration are valid (and PostgreSQL is operational in `APP_ENV=production`), or `503 Service Unavailable` otherwise.

## Phase 5.1 Authentication & Guest Demo Endpoints
- `POST /api/v1/auth/guest` — Issue a server-signed HS256 JWT and HttpOnly `proofstack_session` cookie for an isolated `guest-*` workspace (rate-limited)
- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me` — Account registration, login, session revocation, and current principal inspection
