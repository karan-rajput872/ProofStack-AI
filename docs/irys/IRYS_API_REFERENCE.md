# Irys API Reference (`/api/v1/irys`)

All endpoints require authentication (`Bearer` JWT or `proofstack_session` cookie) and enforce workspace isolation.

- `GET /api/v1/irys/status?allow_mock=false` — Returns `IrysStatusResponse` (`DISABLED`, `NOT_CONFIGURED`, `BLOCKED`, or `READY`). Never exposes signer private keys.
- `GET /api/v1/irys/runs/{run_id}/preview` — Returns `IrysEligibilityPreviewResponse` with sanitized manifest, byte size, SHA-256 hash, and public disclosure warning.
- `GET /api/v1/irys/runs/{run_id}/records` — Lists `IrysArtifactView` and `IrysTransactionView` records for the run.
- `POST /api/v1/irys/runs/{run_id}/upload` — Body `{ "approved": true, "allow_mock": false }`. Requires explicit `approved=true`, enforces `IRYS_UPLOAD_MAX_BYTES`, rate limits, idempotency, and gateway read-back verification.
- `POST /api/v1/irys/transactions/{tx_record_id}/verify` — Re-fetches from `IRYS_GATEWAY_URL/<txId>` and verifies SHA-256.
