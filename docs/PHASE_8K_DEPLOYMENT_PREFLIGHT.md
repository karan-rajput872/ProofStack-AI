# Phase 8K Deployment Preflight — ProofStack AI
- **Architecture:** Vercel Hobby (Frontend) + Render Free Web Service (`render.yaml`, `backend/Dockerfile`) + Neon Free PostgreSQL (`-pooler` runtime + direct migration URL) + Supabase Storage S3 (zero-card free tiers).
- **Runbook:** Full step-by-step PowerShell and dashboard instructions documented in `docs/PHASE_6K_DEPLOYMENT_RUNBOOK.md`.
- **Gate:** Stopped before any external provisioning, secret entry, or hosted migration.
