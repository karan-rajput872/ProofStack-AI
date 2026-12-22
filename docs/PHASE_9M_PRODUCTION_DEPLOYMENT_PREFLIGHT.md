# Phase 9M Production Deployment Preflight — ProofStack AI
- Target stack: Vercel Hobby + Render Free Web Service + Neon Free PostgreSQL + Supabase Storage S3 (zero-card free tiers).
- `.\.venv\Scripts\python.exe -m app.config_check` returns `CONFIG_CHECK=PASS` locally; `APP_ENV=production` rejects missing `DATABASE_URL`, missing `AUTH_SECRET_KEY`, `STORAGE_BACKEND=local`, and `localhost` CORS.
- **Gate:** Stopped prior to external provisioning/deployment. See `docs/PHASE_6K_DEPLOYMENT_RUNBOOK.md` and `docs/ENVIRONMENT_VARIABLE_REFERENCE.md`.
