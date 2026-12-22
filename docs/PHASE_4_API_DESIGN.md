# ProofStack AI — Phase 4 API Design

All endpoints are prefixed with `/api/v1`, require `Principal` workspace authorization, and return `404` for cross-workspace or missing resources.

## Research Runs (4A & 4D)
- `POST /research-sessions/{session_id}/runs` — Create & execute a `ResearchRun`
- `GET /research-sessions/{session_id}/runs` — List runs (paginated)
- `GET /research-sessions/{session_id}/runs/{run_id}` — Get run detail
- `GET /research-runs/{run_id}` — Get run detail by ID
- `GET /research-runs/{run_id}/events` — Get run events
- `GET /research-runs/{run_id}/snapshot` — Get immutable redacted snapshot
- `GET /research-runs/{run_id}/manifest` — Get reproducibility manifest
- `POST /research-runs/{run_id}/cancel` — Cancel `queued`/`running` run
- `POST /research-runs/{run_id}/reproduce` — Create a new run reproducing configuration
- `POST /research-runs/compare` — Compare two runs (`run_a_id`, `run_b_id`)
- `GET /research-runs/{run_id}/comparisons/{comparison_id}` — Retrieve saved comparison

## Source Verification (4B)
- `POST /research-sessions/{session_id}/sources/{source_id}/verify` — Verify local or URL source
- `GET /research-sessions/{session_id}/sources/{source_id}/verifications` — List verification history
- `POST /research-sessions/{session_id}/sources/url` — Register & safely verify an external URL source

## Reports & Exports (4E)
- `POST /research-runs/{run_id}/reports` — Generate report (`report_type`, `report_format`: `md` | `pdf` | `docx`)
- `GET /research-runs/{run_id}/reports` — List reports for a run
- `GET /research-reports/{report_id}` — Get report metadata
- `GET /research-reports/{report_id}/download` — Authorized file download
