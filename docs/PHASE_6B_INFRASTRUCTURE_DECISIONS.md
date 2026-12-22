# Phase 6B Infrastructure Decisions — ProofStack AI
| Component | Selected Free-Tier Provider | Free Limits & Key Constraints | Card Required? |
|---|---|---|---|
| Frontend | Vercel Hobby | 100 GB Fast Data Transfer, 10 GB Fast Origin Transfer, 300s Fluid Compute | No |
| Backend | Render Free Web Service | 750 hrs/mo, 15-min idle spin-down (~1m cold start), ephemeral local disk | No |
| Database | Neon Free PostgreSQL | 1 GB storage, 100 CU-hrs/mo, built-in PgBouncer (`-pooler`), no 30-day expiry | No |
| Object Storage | Supabase Storage S3 | 1 GB S3-compatible storage, 5 GB egress, pauses after 7 days idle | No |
| Blackboard | `@iqidis/blackboard-mcp@0.1.3` + DB recovery | Pinned in `Dockerfile`; DB-backed `BlackboardStateRecord` survives Render restarts | No |
