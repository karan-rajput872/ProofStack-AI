# Irys SDK and Network Research (Phase One)

**Research Date:** 2026-12-22  
**Official Sources:**
- Irys Docs: https://docs.irys.xyz
- Irys JS SDK: https://github.com/Irys-xyz/js-sdk
- Irys Docs v2: https://github.com/Irys-xyz/Irys-docs-v2

---

## 1. Current Official SDK vs Deprecated Alternatives

| Package | Status | Decision |
|---|---|---|
| `@irys/upload` + `@irys/upload-ethereum` | **Current Official Modular SDK** | **CHOSEN** — Server-side Node.js signer via `Uploader(Ethereum).withWallet(privateKey).withRpc(rpcUrl).devnet()` |
| `@irys/sdk` | **Deprecated** | **REJECTED** — Legacy monolithic package |
| Legacy Arweave bundler SDKs | **Deprecated** | **REJECTED** |

---

## 2. Verified Network, Gateway, and Cost Facts

1. **Test Network:** Irys **Devnet** (`.devnet()`), using free faucet/testnet tokens (e.g., Sepolia ETH via `IRYS_RPC_URL`). Data uploaded to Devnet is temporary (retained for ~60 days, not permanent).
2. **Mainnet:** Requires funded tokens and is **disabled by default** (`IRYS_ALLOW_MAINNET=false`).
3. **Official Gateway:** `https://gateway.irys.xyz/<transactionId>` — supports immediate HTTP `GET` read-back so ProofStack AI can recompute SHA-256 against the exact uploaded canonical bytes.
4. **Transaction Receipt:** `irysUploader.upload(data, { tags })` returns a receipt containing `id` (the Irys transaction ID).
5. **RPC Requirement:** Devnet/Ethereum signing requires `IRYS_RPC_URL` (e.g., an EVM Sepolia RPC endpoint) alongside `IRYS_SIGNER_PRIVATE_KEY` (backend-only).

---

## 3. Chosen Integration Route for ProofStack AI

- **Backend Python Service (`backend/app/services/irys_storage_service.py`)** + **Adapter Boundary (`backend/app/integrations/irys_sdk_adapter.py`)**:
  - `MockIrysAdapter`: Deterministic offline/test adapter (explicitly tagged `mode="mock"`, never reported as real blockchain verification).
  - `NodeIrysSdkAdapter`: Invokes an isolated Node.js helper (`backend/irys_bridge/upload.mjs`) using `@irys/upload` + `@irys/upload-ethereum`, passing `IRYS_SIGNER_PRIVATE_KEY` solely via subprocess environment variables (never CLI args or logs), then verifies read-back via `https://gateway.irys.xyz/<tx_id>`.
- **Three Distinct Persistence Layers Preserved:**
  1. **Local Blackboard (`@iqidis/blackboard-mcp` / DB recovery):** Intermediate agent coordination.
  2. **Supabase S3 Object Storage:** Private user documents and reports.
  3. **Irys Datachain:** Explicitly approved, sanitized research execution manifests only.
