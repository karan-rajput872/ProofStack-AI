# 00 — Final Baseline Audit

**Published Baseline:** `main` @ `084b4c31a8693c70956f62ab2ba7f6ed438ebd6e`  
**Live Frontend:** `https://proofstack-ai-zeta.vercel.app/`  
**Live Backend:** `https://proofstack-ai-backend.onrender.com`  

## Requirements Traceability Matrix

| Requirement | State at Checkpoint 1 | Evidence | Final Action |
| :--- | :--- | :--- | :--- |
| Public GitHub repository | `PASS` | `karan-rajput872/ProofStack-AI` (`main`) | Verified |
| Clear README | `PARTIAL` | Stale `0.1.3` ref, missing live URLs/licence | Updated `README.md` |
| Open-source licence | `MISSING` | No `LICENSE` at root | Added MIT `LICENSE` (user approved) |
| Working public app | `PASS` (with timeout/logout UX gaps) | Render `200`, Vercel `084b4c3` | Fixed timeout warning + `401` state cleanup + added 5 Vitest tests |
| 3-min demo + voice-over | `EXTERNAL_ACTION_REQUIRED` | Not yet recorded | Storyboard, script, `captions.srt`, checklist prepared |
| Public YouTube/LinkedIn post | `EXTERNAL_ACTION_REQUIRED` | Not yet published | Copy & tags prepared in `06_GO_TO_MARKET.md` |
| Irys integration (optional) | `PASS` (Devnet qualified, prod locked) | Tx `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn` | Documented in `docs/IRYS_INTEGRATION.md` |
