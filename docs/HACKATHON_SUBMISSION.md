# ProofStack AI — Hack2Skill Submission Package (Track 02)

- **Project Title:** ProofStack AI
- **Tagline:** From AI-generated answers to evidence-backed intelligence.
- **Hackathon:** IRYS Presents Prove & Build — Hack2Skill (Track 02: Open-Source Engineering & Building)
- **Repository:** `https://github.com/karan-rajput872/ProofStack-AI`

## Problem Statement
Conventional AI research assistants generate opaque answers without transparent source provenance, persistent shared multi-agent state, contradiction detection, or reproducible audit trails.

## Proposed Solution & Six-Agent Architecture
ProofStack AI coordinates six specialized agents (**Planner**, **Analyst**, **Evidence**, **Contradiction**, **Verification**, **Synthesis**) over a persistent Blackboard (`@iqidis/blackboard-mcp` + DB recovery), pairing 10-dimension claim quality assessments, interactive `@xyflow/react` knowledge graphs, and multi-format reports (Markdown, PDF, DOCX with `X-Content-SHA256`) with verifiable **Irys Devnet** provenance.

## Verified Irys Devnet Evidence
- **Network / Token:** Irys `devnet` / `ethereum` (`https://devnet.irys.xyz`)
- **Verified Synthetic Qualification Upload:** `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`
- **Gateway URL:** `https://gateway.irys.xyz/E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`
- **Payload Size & SHA-256:** `164` bytes (`application/json`), `77cd1a232e13d3a32b40b5526c61d991d5111577456100181b753e587640d44d` (gateway readback `VERIFIED`)

## Known Limitations
- Irys Devnet retains uploads for ~60 days; Mainnet remains disabled (`IRYS_ALLOW_MAINNET=false`).
- Public Vercel/Render URLs, live Neon `0010` migration, and Supabase S3 live qualification remain pending external dashboard deployment.
