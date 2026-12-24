# Workstream D — Live AI Provider & Six-Agent Qualification

**Status:** `BLOCKED — LIVE AI PROVIDER CREDENTIALS NOT CONFIGURED` in Antigravity subshell (Mocked retry/timeout verification `PASS`)

- **Qualification Runner:** [qualify_live_ai.py](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/scripts/qualify_live_ai.py)
- **Provider Implementation:** [llm_provider.py](file:///c:/Users/KIIT/OneDrive/Documents/Antigarvity%20Projets/ProofStack-AI/backend/app/services/llm_provider.py)
  - **Model:** `gemini-3.8-flash` (overridable via `GEMINI_MODEL`) on `POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` with `x-goog-api-key` header and `system_instruction`.
  - **Timeouts:** `httpx.Timeout(connect=10.0, read=45.0, write=15.0, pool=10.0)`.
  - **Bounded Retries:** Max `3` total attempts on transient errors (`408`, `429` with `Retry-After`, `500`, `502`, `503`, `504`, `TimeoutException`, `ConnectError`, `RemoteProtocolError`), backoff `~2.0s` then `~5.0s` + jitter (capped at `15.0s`). Non-retryable errors (`400`, `401`, `403`, `404`, malformed JSON, `SAFETY`/empty candidates) fail immediately on attempt 1.
- **Mocked Unit Verification (`tests/test_live_ai_qualification.py`):** 7 tests (8 total with `test_live_llm_provider_error_paths_with_mock_http`) covering all retry, no-retry, `Retry-After`, `SAFETY`, empty candidate, and secret redaction paths — all **PASSED**.
- **Manual Command for Live Gemini Qualification (run in your PowerShell session where `$env:GEMINI_API_KEY` is set):**
  ```powershell
  .\backend\.venv\Scripts\python.exe scripts\qualify_live_ai.py --json-out docs\external_qualification\live-ai-qualification.json
  ```
