# 09 — Hackathon Requirements Matrix (Challenge 02 – Build & Contribute)

| Requirement | Why It Matters | Supporting Feature | Evidence Location | Verification Method | Current Status | Remaining Action | Owner |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Public GitHub repository | Mandatory open-source entry | Full monorepo on `main` | `https://github.com/karan-rajput872/ProofStack-AI` | `git ls-remote`, commit `095ad1c` | `PASS` | Push final docs/UX polish after approval | User |
| Complete README | Judge & developer onboarding | Architecture, setup, stack, tests, licence | [README.md](../../README.md) | Link & content audit | `PASS` | None | Antigravity |
| Open-source licence | Required for open-source submission | MIT License | [LICENSE](../../LICENSE) | File check | `PASS` | None | Antigravity |
| Working public application | Judges test live product | Vercel + Render + Neon + Supabase S3 | `https://proofstack-ai-zeta.vercel.app/` | `curl` + live API smoke | `PASS` | None (redeploy after final push) | Antigravity / User |
| 3-minute demo video + voice-over | Mandatory walkthrough deliverable | Storyboard, script, checklist, `captions.srt` | `submission_assets/demo/` | Asset review | `PENDING_USER_ACTION` | Record, sync captions, publish to YouTube/LinkedIn | User |
| Public social media post | Mandatory launch post with demo video | LinkedIn & short social copy | `docs/submission/14_SOCIAL_LAUNCH_PACKAGE.md` | Copy review | `PENDING_USER_ACTION` | Publish post with live video URL | User |
| Technical quality | 1/3 judging weight | 114+ backend, 17+ frontend, 9 bridge tests, security hardening | `docs/submission/10_FINAL_QUALIFICATION_REPORT.md` | Automated test suites | `PASS` | Re-run after final edits | Antigravity |
| Irys integration (optional) | Encouraged provenance layer | Adapter, Node bridge, Devnet tx `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn` | [IRYS_INTEGRATION.md](../IRYS_INTEGRATION.md) | Bridge tests + gateway SHA-256 | `PASS` (Devnet qualified, prod locked) | Keep prod locks disabled | Antigravity |
| Submission form | Final entry submission | Copy/paste-ready fields | `docs/submission/15_FINAL_SUBMISSION_PACKAGE.md` | Field checklist | `PENDING_USER_ACTION` | Paste video/social URLs & submit | User |
