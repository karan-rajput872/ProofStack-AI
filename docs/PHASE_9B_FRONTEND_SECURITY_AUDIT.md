# Phase 9B Frontend Security Audit — ProofStack AI
- **Next.js 16.5.3 & PostCSS:** `npm ls` confirms `next@16.5.3`, `@tailwindcss/postcss@4.3.5`, and `postcss@8.5.35` (patched against `GHSA-qx2v-qp2m-jg93`, `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`). `npm audit --omit=dev` returns `0` vulnerabilities.
- **Security Headers (`frontend/next.config.ts`):** Added `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy: camera=(), microphone=(), geolocation=()`.
- **Authorization:** Strictly enforced server-side (`get_current_principal`); zero secrets in `NEXT_PUBLIC_*`.
