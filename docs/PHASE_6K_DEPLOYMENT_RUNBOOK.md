# Phase 6K Deployment Runbook & External Approval Gate — ProofStack AI

> **STOP GATE:** Do NOT execute any step below without explicit user approval. Never commit or paste real secrets into code or chat.

## Step-by-Step Deployment Procedure (PowerShell + Dashboards)
1. **[Manual — Neon]** Create a Neon Free PostgreSQL project. Copy both the **direct** connection string (for migrations) and **`-pooler`** connection string (for runtime `DATABASE_URL`).
2. **[Manual — Supabase]** Create a Supabase Free project and private Storage bucket (e.g., `proofstack-artifacts`). Note the S3 endpoint URL, region, Access Key ID, and Secret Access Key.
3. **[Local Migration After Approval]** From `backend/`:
   ```powershell
   $env:DATABASE_URL="postgresql+psycopg://<DIRECT_NEON_URL>"
   .\.venv\Scripts\alembic.exe upgrade head
   ```
4. **[Manual — Render]** Create a Render Free Web Service from `render.yaml` (`rootDir: backend`, `dockerfilePath: ./Dockerfile`). Set `APP_ENV=production`, `EXECUTION_MODE=demo`, `AUTH_SECRET_KEY` (32+ random chars), `DATABASE_URL` (Neon `-pooler`), `CORS_ALLOWED_ORIGINS` (your Vercel HTTPS URL), `STORAGE_BACKEND=s3`, `S3_BUCKET_NAME`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`.
5. **[Verify Backend]** `Invoke-RestMethod https://<render-host>/api/v1/health/ready` → expect HTTP `200`.
6. **[Manual — Vercel]** Import `frontend/` into Vercel Hobby. Set `NEXT_PUBLIC_API_BASE_URL=https://<render-host>` and `NEXT_PUBLIC_EXECUTION_MODE=demo`. Deploy.
7. **[Smoke Test]** Open Vercel URL → click **Enter Demo** → create session → upload `samples/urban_air_pollution_brief.txt` → execute → export Markdown/PDF report.

## Rollback Plan
- **Frontend:** Promote previous immutable deployment in Vercel Dashboard.
- **Backend:** Roll back to previous deploy in Render Dashboard.
- **Database:** Restore Neon branch to pre-migration point-in-time snapshot.
