# 15 — Final Hackathon Submission Package (Copy/Paste Ready)

- **Challenge:** `Challenge 02 – Build & Contribute`
- **Application Name:** `ProofStack AI`
- **What did you build on?** `Other`
- **Public GitHub URL:** `https://github.com/karan-rajput872/ProofStack-AI`
- **Live Deployment URL:** `https://proofstack-ai-zeta.vercel.app/`
- **Backend Readiness URL:** `https://proofstack-ai-backend.onrender.com/api/v1/health/ready`
- **Social Media / Demo Video URL:** `[INSERT_PUBLIC_YOUTUBE_OR_LINKEDIN_VIDEO_URL]` *(Pending user upload)*
- **Product Summary:** ProofStack AI is an evidence-first autonomous research platform that coordinates six specialized AI agents to investigate research questions, organize source-backed evidence, detect contradictions, verify claims, and generate reproducible research reports.
- **Coolest Thing About the Work:** Instead of generating unverified chat prose, ProofStack AI persists a 6-agent pipeline (`Planner`, `Analyst`, `Evidence`, `Contradiction`, `Verification`, `Synthesis`), surfaces conflicting claims without hiding uncertainty, builds an interactive Knowledge Graph, exports SHA-256-verified Markdown/PDF/DOCX reports to private Supabase S3 storage, and integrates a privacy-safe Irys Datachain provenance workflow (Devnet-verified, safely locked in production).
- **Elevator Pitch:** AI can answer questions in seconds, but trusting those answers requires evidence. ProofStack AI turns AI-assisted research into an inspectable, traceable, and reproducible workflow where six specialized agents gather sources, surface contradictions, verify claims, and export verifiable reports.
- **Known Limitations (Honest Disclosure):** Production runs in deterministic `EXECUTION_MODE=demo` (`LLM_PROVIDER=none`) without a live Gemini API key, and `IRYS_ENABLED=false` keeps live blockchain uploads disabled while preserving verified Devnet qualification (`E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`).
