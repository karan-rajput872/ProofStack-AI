# Phase 5 Frontend Deployment Readiness — ProofStack AI

- **Framework:** Next.js `15.5.31`, React `19`, TypeScript strict mode, Tailwind CSS v4.
- **Environment Variable:** Set `NEXT_PUBLIC_API_BASE_URL` in Vercel Project Settings to the deployed Render HTTPS URL (no trailing slash).
- **Routes Verified in Build:** `/`, `/dashboard`, `/research`, `/knowledge-graph`, `/research-runs/[runId]`.
- **Windows OneDrive Build Note:** If rebuilding locally on OneDrive after a previous build, clear `.next` first (`Remove-Item -Recurse -Force .next -ErrorAction SilentlyContinue; npm run build`) to prevent OneDrive `EINVAL: invalid argument, readlink` errors.
