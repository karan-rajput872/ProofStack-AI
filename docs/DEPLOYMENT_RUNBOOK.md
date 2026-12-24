# ProofStack AI — Production Deployment Runbook (Vercel + Render + Neon + Supabase)

> **Status:** Prepared locally (`DEPLOYMENT_PREPARATION_PASS` / external dashboard provisioning & production migration pending explicit user execution). Never commit secrets or `.env` files.

## 1. Architecture
- **Frontend:** Vercel Hobby (`Root Directory: frontend`, Next.js 16, `npm ci`, `npm run build`)
- **Backend:** Render Free Web Service (`render.yaml`, `backend/Dockerfile`, binds `0.0.0.0:${PORT:-8000}`, health check `/api/v1/health/ready`)
- **Database:** Neon Serverless PostgreSQL (pooled URL for runtime `DATABASE_URL`; direct non-pooled URL for manual Alembic migrations)
- **Object Storage:** Supabase Storage private bucket `proofstack-documents` (`STORAGE_BACKEND=s3`)
- **AI:** Gemini (`GEMINI_MODEL=gemini-3.1-flash-lite`, `GEMINI_FALLBACK_MODEL=gemini-2.5-flash`)
- **Irys Provenance:** Preserved Devnet qualification (`E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`); live mutations locked (`IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`).

## 2. Neon PostgreSQL Migration Procedure (Manual Pre-Deploy Gate)
1. Confirm target database is the intended Neon database (not an unknown or populated production DB without backup).
2. Check current revision using the direct Neon URL:
   ```powershell
   $env:DATABASE_URL = "<NEON_DIRECT_URL>"
   cd backend; .\.venv\Scripts\alembic.exe current
   ```
3. Apply migrations to head `0010_phase_irys_composite_fk`:
   ```powershell
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. **Rollback:** Restore Neon branch/snapshot or run `alembic downgrade <prior_rev>` against a verified backup.

## 3. Render & Vercel Environment Variables (Names Only — No Secrets)
- **Render (`proofstack-ai-backend`):** `APP_ENV=production`, `EXECUTION_MODE=demo` (or `live` once `GEMINI_API_KEY` is set), `DATABASE_URL` (Neon pooled), `AUTH_SECRET_KEY` (32+ random bytes), `CORS_ALLOWED_ORIGINS` (exact Vercel origin, e.g. `https://<app>.vercel.app`), `STORAGE_BACKEND=s3`, `S3_BUCKET_NAME=proofstack-documents`, `S3_REGION=ap-south-1`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `LLM_PROVIDER`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.1-flash-lite`, `GEMINI_FALLBACK_MODEL=gemini-2.5-flash`, `IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`, `RATE_LIMIT_ENABLED=true`.
- **Vercel (`frontend`):** `NEXT_PUBLIC_API_BASE_URL=https://<render-service>.onrender.com`, `NEXT_PUBLIC_EXECUTION_MODE=demo`.

## 4. Post-Deploy Smoke Checks
```powershell
Invoke-WebRequest -UseBasicParsing "https://<render-service>.onrender.com/health"
Invoke-WebRequest -UseBasicParsing "https://<render-service>.onrender.com/api/v1/health/ready"
Invoke-WebRequest -UseBasicParsing "https://<app>.vercel.app"
```
