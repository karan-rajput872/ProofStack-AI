# Phase 5 Deployment Plan — ProofStack AI

## 1. Deployment Readiness Inventory
| Component | Current State | Deployment Requirement | Status |
|---|---|---|---|
| Next.js frontend | Next.js 15.5.31, React 19, `next build` verified | Public HTTPS frontend (`NEXT_PUBLIC_API_BASE_URL` configured) | Ready for Vercel Hobby |
| FastAPI backend | FastAPI + Uvicorn, `/health` & `/api/v1/health/ready` | Public HTTPS API without `--reload` | Ready (`backend/Dockerfile`, `render.yaml`) |
| Database | SQLite dev DB (`0006_phase4_repro_reports`), SQLAlchemy + `psycopg` | Persistent PostgreSQL (`DATABASE_URL`) | Config ready; PG test skipped locally |
| File storage | `LocalStorageBackend` (`./data/uploads`) | Persistent object storage across redeploys | Local ready; S3/Supabase adapter needed for durable Render Free storage |
| Irys Blackboard | `IrysAdapter` (`unconfigured` demo store + `mcp_stdio` `@iqidis/blackboard-mcp`) | Node.js 20 in container; persistent state | Included in `Dockerfile`; ephemeral on Render Free |
| LLM provider | Provider-agnostic (`none`, `gemini`, `openai`, `anthropic`) | Explicit `demo` or live API key | Demo ready; live key optional |
| Authentication | `get_current_principal` (`HTTP 401` in `production` without auth) | Token/OAuth verifier before multi-user public launch | Guarded; demo-mode/auth gate documented |
| Reports | Markdown, PDF (`fpdf2`), DOCX (`python-docx`) + SHA-256 | Secure authorized download | Ready |
| Observability | Structured logging + `/api/v1/health/ready` | Safe logs without secrets | Ready |

## 2. Deployment Gate
No external deployment, billing activation, or production migration has been executed. Explicit user approval is required before provisioning Vercel, Render, Neon, or Supabase resources.
