# Phase 8B Next.js & PostCSS Security Remediation — ProofStack AI
- **Root Cause:** `next@15.5.31` (latest 15.x backport) bundled `postcss@8.4.31` inside `node_modules/next/node_modules/postcss`, preventing root npm `overrides` from resolving cleanly (`ELSPROBLEMS`).
- **Remediation:** Upgraded `next` to `^16.5.3` (React `19.3.1` peer-compatible).
- **Verification:** `npm audit --omit=dev` now exits `0` with **`found 0 vulnerabilities`**. Dev-only `vitest`/`tinypool` advisories remain in `devDependencies` only (not shipped in production).
