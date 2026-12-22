# Phase 5 LLM & Demo-Mode Qualification — ProofStack AI

- **Provider Abstraction:** `build_llm_provider(settings, mode)` supports `demo` (deterministic local synthesis) and `live` (`gemini`, `openai`, `anthropic`).
- **Fail-Closed Live Validation:** Requesting `execution_mode=live` or `reproduce(..., execution_mode="live")` without a configured real API key returns `HTTP 400` rather than silently falling back to fake live data.
- **Demo Mode Guarantees:** Real SQLite/PostgreSQL persistence, real document extraction (PDF/DOCX/TXT/CSV) & SHA-256 provenance, real Blackboard state, real 10-dimension evidence quality scoring, and real Markdown/PDF/DOCX report generation.
