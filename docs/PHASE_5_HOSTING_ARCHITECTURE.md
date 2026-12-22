# Phase 5 Hosting Architecture — ProofStack AI

## Recommended Zero-Cost Free-Tier Architecture (No Credit Card Required)
1. **Frontend — Vercel Hobby Plan:**
   - Native Next.js 15 support, automatic HTTPS, 100 GB Fast Data Transfer, 10 GB Fast Origin Transfer, 300s Fluid Compute max duration, no credit card required (non-commercial/personal/hackathon use).
2. **Backend — Render Free Web Service (`render.yaml` + `backend/Dockerfile`):**
   - Free 750 instance hours/month, HTTPS, Docker runtime (Python 3.12 + Node.js 20 LTS for `@iqidis/blackboard-mcp`), no credit card required.
   - **Verified Limitations:** Sleeps after 15 minutes of inactivity (~1 min cold start) and uses an **ephemeral filesystem** (local uploads, reports, and `.blackboard` JSON files are wiped on spin-down or redeploy).
3. **Database — Neon Serverless Postgres Free Tier:**
   - 1 GB storage, 100 CU-hours/month, built-in PgBouncer (`-pooler` up to 10,000 connections), auto-suspend after 5 min (~300–500 ms wake), **no 30-day expiration** (unlike Render Free Postgres), no credit card required.
4. **Persistent Object Storage (Recommended Upgrade for Durable Files):**
   - **Supabase Storage Free Tier:** 1 GB S3-compatible object storage, 5 GB egress, **no credit card required** (auto-pauses after 7 days of inactivity without deleting data).
   - **Alternative — Cloudflare R2:** 10 GB/month, 0 egress fee, but **requires a credit card on file**.
   - **Hackathon Demo Caveat:** On Render Free without an S3-compatible backend wired, `LocalStorageBackend` persists uploads/reports only while the container stays warm.
