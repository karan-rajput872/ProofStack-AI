# 16 — PowerShell Verification Guide

## Project Directory
`C:\Users\KIIT\OneDrive\Documents\Antigarvity Projets\ProofStack-AI`

## Commands (Windows PowerShell 5.1)
- **Full verification (local + live Render/Vercel checks):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\final_submission_verify.ps1
  ```
- **Local-only verification (no network):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\final_submission_verify.ps1 -NoNetwork
  ```
- **Quick local sanity check (skips `next build` and full pytest, runs `test_app` + `phase5`):**
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\final_submission_verify.ps1 -Quick -NoNetwork
  ```

## Expected Output & Recovery
- Exits `0` with `FINAL_VERIFY=PASS` when all checks succeed.
- Exits `1` with `FINAL_VERIFY=FAIL` if any required file, lint, typecheck, test, build, or live health check fails.
- If `Live Render Readiness` times out on cold start, wait ~30–60s for Render Free to wake up and re-run.
