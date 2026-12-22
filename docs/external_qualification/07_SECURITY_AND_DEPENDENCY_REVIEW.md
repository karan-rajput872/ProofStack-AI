# Workstream H — Security & Dependency Review

**Status:** `LOCALLY VERIFIED`

- **Frontend Production Audit (`npm audit --omit=dev`):** `0 vulnerabilities`.
- **Frontend Full Audit (`npm audit`):** 5 dev/test-only vulnerabilities (`@vitest/mocker`, `tinypool`, `parse5`, `jsdom`, `vitest`) requiring breaking major upgrades (`vitest@5.1.2`, `jsdom@31.3.0`) — documented as accepted dev-only risk.
- **Backend Security:** HS256 JWT + scrypt + DB session revocation, `404` workspace isolation, `403` CSRF Origin checks, SSRF protections, upload validation, secret redaction, and prompt-injection isolation verified (`70 passed, 1 skipped`).
