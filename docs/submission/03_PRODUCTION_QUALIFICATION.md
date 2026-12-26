# 03 — Production Qualification

- **Frontend URL:** `https://proofstack-ai-zeta.vercel.app/` (`HTTP 200` on `/`, `/dashboard`, `/research`, `/knowledge-graph`; verified serving `084b4c3`)
- **Backend URL:** `https://proofstack-ai-backend.onrender.com` (`HTTP 200` on `/api/v1/health/ready`)
- **Database:** Neon PostgreSQL (`neondb`, `0010_phase_irys_composite_fk`, operational)
- **Object Storage:** Supabase S3 (`proofstack-documents`, `ap-northeast-2`, operational)
- **Execution Mode:** `demo` (`LLM_PROVIDER=none`, `IRYS_ENABLED=false`)
- **Pending Redeploy:** Local Checkpoint 2–8 fixes (timeout warning + logout state cleanup + Vitest tests + `LICENSE` + `README.md` + docs) await user approval to commit, push, and redeploy.
