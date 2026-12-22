# ProofStack AI — Phase 4 Architecture

## 1. Entity Separation
- **ResearchSession:** Persistent research workspace owned by `workspace_id`.
- **ResearchRun:** A single immutable-snapshot execution of a session (`run_number`, `status`, `configuration_snapshot`, `source_manifest`, `result_manifest`).
- **SourceVerification:** Versioned verification state for a `ResearchSource` (`verified`, `partially_verified`, `unavailable`, `invalid`, `not_applicable`).
- **ClaimAssessment:** Versioned evaluation of a `ResearchClaim` with 10 explainable evidence-quality dimensions.
- **ResearchReport:** Immutable exported artifact (`md`, `pdf`, `docx`) tied to a specific `ResearchRun`.

## 2. Security Boundaries
- **Secret Redaction:** `configuration_snapshot` and `provider_configuration_snapshot` strip all API keys, tokens, and database passwords before persistence.
- **SSRF Protection (`url_verification.py`):** Only `http`/`https` schemes permitted; DNS resolution checked against loopback, link-local, and RFC1918/private IP ranges (`ipaddress.ip_address(...).is_private | is_loopback | is_link_local | is_reserved`); redirects re-validated; bounded timeout & response size.
- **Report Download Authorization:** Every report download checks `workspace_id` ownership and serves from `LocalStorageBackend` without exposing server paths.
