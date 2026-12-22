# Manual External Setup & Qualification Handoff Guide (Workstream N)

> **Security Rule:** Never paste passwords, API keys, or connection strings into chat or commit them to `.env` files in Git. Set them only in your local PowerShell session or provider secret managers.

## 1. PostgreSQL / Neon
1. Create a Neon PostgreSQL database and copy the `postgresql+psycopg://...` connection string.
2. In PowerShell:
   ```powershell
   $env:TEST_POSTGRES_URL = "postgresql+psycopg://<user>:<password>@<host>/<db>?sslmode=require"
   cd backend
   .\.venv\Scripts\alembic.exe upgrade head
   cd ..
   .\backend\.venv\Scripts\python.exe scripts\qualify_postgres.py
   ```

## 2. S3 / Supabase Object Storage
1. Create a private bucket in Supabase Storage (S3 compatibility enabled) or AWS S3.
2. In PowerShell:
   ```powershell
   $env:STORAGE_BACKEND = "s3"
   $env:S3_BUCKET_NAME = "<your-bucket>"
   $env:S3_REGION = "auto"
   $env:S3_ENDPOINT_URL = "https://<project-ref>.supabase.co/storage/v1/s3"
   $env:S3_ACCESS_KEY_ID = "<access-key-id>"
   $env:S3_SECRET_ACCESS_KEY = "<secret-access-key>"
   .\backend\.venv\Scripts\python.exe scripts\qualify_object_storage.py
   ```

## 3. Live AI Provider (Gemini / OpenAI / Anthropic)
```powershell
$env:GEMINI_API_KEY = "<your-key>"   # or OPENAI_API_KEY / ANTHROPIC_API_KEY
.\backend\.venv\Scripts\python.exe scripts\qualify_live_ai.py
```

## 4. Docker Runtime
1. Install Docker Desktop for Windows and ensure `docker --version` works.
2. Run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\qualify_docker.ps1
   ```

## 5. Unified Qualification Re-Run & Hosting Deployment
1. Re-run the unified orchestrator after configuring the above:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\run_external_qualification.ps1
   ```
2. Deploy Backend to **Render** using [render.yaml](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/render.yaml) (set `DATABASE_URL`, `CORS_ALLOWED_ORIGINS`, `S3_*` secrets in Render Dashboard) and Frontend to **Vercel** (set `NEXT_PUBLIC_API_BASE_URL` to the Render URL).
