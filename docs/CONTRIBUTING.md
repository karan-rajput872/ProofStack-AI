# Contributing to ProofStack AI

1. Fork the repository and create a feature branch from `main`.
2. Follow the local setup instructions in [README.md](../README.md) (`backend/.env.example` and `frontend/.env.example`).
3. Never commit `.env`, `.env.local`, private keys, or database files.
4. Run all verification suites before opening a pull request:
   - `cd backend; .\.venv\Scripts\python.exe -m pytest -v`
   - `node --test backend\irys_bridge\test_bridge.mjs`
   - `cd frontend; npm run lint; npm run typecheck; npx vitest run; npm run build`
5. Keep Alembic migrations forward-only and preserve Irys safety locks (`IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`).
