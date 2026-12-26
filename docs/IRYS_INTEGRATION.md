# ProofStack AI — Irys Datachain Integration

## Architecture & Safety Model

ProofStack AI uses two complementary Irys-aligned layers:
1. **Blackboard State (`IrysAdapter`):** Supports `@iqidis/blackboard-mcp` (`mcp_stdio`) or the DB-backed `DemoBlackboardStore` (`unconfigured` in demo production).
2. **Datachain Provenance (`IrysStorageService` + `backend/irys_bridge/`):** Prepares sanitized manifest v2.0 payloads (`approved_content_hash` + `409` drift protection) and executes Devnet transactions only when all safety locks are explicitly unlocked.

## Production Configuration & Safety Locks

Production defaults keep financial and upload operations disabled:
- `IRYS_INTEGRATION_MODE=unconfigured`
- `IRYS_ENABLED=false`
- `IRYS_ALLOW_MAINNET=false`
- `IRYS_FUNDING_AUTHORIZED=false`
- `IRYS_FUNDING_UNLOCK=false`

## Completed Devnet Qualification Evidence

- **Network:** Irys Devnet (`https://devnet.irys.xyz`, Ethereum Sepolia L1 funding)
- **Synthetic Upload Transaction:** `E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`
- **Gateway URL:** `https://gateway.irys.xyz/E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`
- **Payload:** `164` bytes, SHA-256 `77cd1a232e13d3a32b40b5526c61d991d5111577456100181b753e587640d44d` (`VERIFIED`)
- **Limitations:** Devnet retains uploads for ~60 days; production research artifacts are not automatically uploaded to Irys while `IRYS_ENABLED=false`.
