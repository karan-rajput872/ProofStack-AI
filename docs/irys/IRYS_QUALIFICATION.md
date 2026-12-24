# Irys Qualification & Limitations

- **Configuration Qualification:** `scripts/qualify_irys_config.ps1` (`BLOCKED` when `IRYS_ENABLED=false` or wallet/RPC missing).
- **Mock / Offline Qualification:** `scripts/qualify_irys_mock.ps1` runs `backend/tests/test_irys_datachain.py` (Alembic `0008`–`0010` roundtrip with composite FK `fk_irys_tx_ws_artifact` and `ON DELETE CASCADE`, manifest determinism, mandatory 64-hex `approved_content_hash` + `409` drift rejection, idempotency, workspace isolation, pinned-IP DNS rebinding protection, mocked gateway read-back & hash mismatch).
- **Live Devnet Qualification (`VERIFIED`):** Sepolia Devnet funding (`0xe4b0cff06dd5b6fc7bea669651064cc138f02ad4813bff4dc2fb28c0b5bcd9dd`, `0x0dc9f084a8a4de8326689c61f39599b01c7591a2898f9d24170a6fd7b7aa1ddd`) and single synthetic Devnet upload (`E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`, `164` bytes, SHA-256 `77cd1a232e13d3a32b40b5526c61d991d5111577456100181b753e587640d44d`) succeeded and passed pinned-IP gateway readback (`https://gateway.irys.xyz/E5c1YAm9pShEPTzUaUqBkPz9V1mHjatKCdMPx3Nd9BSn`). Safety locks remain restored (`IRYS_ENABLED=false`, `IRYS_ALLOW_MAINNET=false`, `IRYS_FUNDING_AUTHORIZED=false`, `IRYS_FUNDING_UNLOCK=false`). Supports `-PreflightOnly` for independent read-only `eth_chainId` (`0xaa36a7`, Ethereum Sepolia) RPC probing without requiring a wallet/private key and without invoking `adapter.upload()`.

## Configuration Variables & Local Setup
Configure locally in `backend/.env` (gitignored, never committed) or in the PowerShell process environment (which overrides `backend/.env`):

| Variable | Purpose | Safe Default |
|---|---|---|
| `IRYS_ENABLED` | Enables Irys Datachain integration | `false` |
| `IRYS_NETWORK` | Selects Irys network (`devnet` only by default) | `devnet` |
| `IRYS_ALLOW_MAINNET` | Mainnet safety gate | `false` |
| `IRYS_USE_MOCK` | Deterministic offline mock mode | `false` |
| `IRYS_TOKEN` | Upload payment token | `ethereum` |
| `IRYS_RPC_URL` | Public HTTPS Ethereum Sepolia RPC endpoint | Not configured |

Local placeholder for `backend/.env` (replace locally with your private Sepolia HTTPS endpoint from a free-tier provider; never commit):
```dotenv
IRYS_RPC_URL=YOUR_PRIVATE_SEPOLIA_HTTPS_RPC_ENDPOINT
```

Read-only RPC preflight command (requires no wallet and submits no transaction):
```powershell
.\scripts\qualify_irys_live.ps1 -PreflightOnly
```

## Devnet Wallet Setup & Funding Model
- **Dedicated Devnet Wallet Generator:** `scripts/create_irys_devnet_wallet.mjs` (never invoked automatically on startup, never prints private keys or mnemonics, validates secp256k1 scalar and derives address via `@ethersproject/wallet`, detects duplicate keys, writes atomically via temp file + rename):
  - Check wallet status without printing secrets: `node scripts/create_irys_devnet_wallet.mjs --check`
  - Generate a dedicated Ethereum Sepolia-funded Irys Devnet wallet into gitignored `backend/.env` (refuses overwrite without `--force` backup): `node scripts/create_irys_devnet_wallet.mjs --write-env`
  - Note: On Windows NTFS, `chmod 0600` is limited by user-profile ACLs; ensure `backend/.env` and any `.env.bak.*` backups remain restricted to your Windows user account and never committed (both are excluded by `.gitignore`).
- **Installed SDK (`@irys/upload@0.0.15`, `@irys/upload-ethereum@0.0.16`, `@irys/upload-core`):** On `devnet`, the SDK connects to `https://devnet.irys.xyz` and Ethereum Sepolia RPC (`ethereum` token). Upload fees are queried via `getPrice(token, bytes)` and loaded bundler balances via `getBalance(address)` (funded via `fund(amount)`). An Ethereum Sepolia L1 wallet balance is **not** automatically equivalent to an Irys bundler node balance. Without a configured wallet/address, funding readiness is `BLOCKED_WALLET_NOT_CONFIGURED`.
- **Idempotency & Persistent Qualification State:** `@irys/upload` does **not** enforce network-level idempotency (`sdk_idempotency_enforced: false`). Authoritative duplicate prevention is enforced persistently by database records (normal app workflow) and `backend/data/irys_qualification_state.json` (standalone qualification workflow, gitignored via `backend/data/`), tracking `UPLOAD_PENDING`, `UPLOAD_OUTCOME_UNKNOWN`, `UPLOADED`, `VERIFIED`, and `FAILED` without deleting history.
- **Qualification Script Modes (`scripts/qualify_irys_live.ps1`):**
  - `-PreflightOnly`: Read-only `eth_chainId` (`0xaa36a7`) check without wallet/upload.
  - `-ReadinessOnly`: Evaluates RPC, wallet (`BLOCKED_WALLET_NOT_CONFIGURED` / `INVALID_WALLET` / `READY`), and SDK bridge readiness.
  - `-FundingCheck`: Read-only `assess.mjs` price & Irys Devnet balance check (`GET /api/v1/irys/funding`), distinguishing `IRYS_BALANCE_SUFFICIENT` vs `IRYS_BALANCE_INSUFFICIENT`.
  - `-FundingDryRun`: Strictly read-only live dry run (`fund.mjs` with `IRYS_FUNDING_DRY_RUN=true`, `IRYS_FUNDING_UNLOCK=false`, `transaction_submitted=false`, `upload_performed=false`). Verifies wallet address, Sepolia chain ID (`0xaa36a7`), Sepolia L1 balance, Irys Devnet price/balance, `BigInt` shortfall principal, official SDK bundler destination, L1 gas estimate, 20% gas safety margin (`estimatedGas * 20 / 100`), `IRYS_FUNDING_MAX_WEI` cap, remaining Sepolia ETH, and lockfile/funding state without calling `createTx`, `sendTx`, `confirmationPoll`, or `submitFundTransaction`.
  - `-InspectFundingState`: Read-only inspection of `backend/data/irys_funding_state.json` and `.lock` lockfile ownership metadata.
  - `-ReconcileFundingState`: Recovery-only state reconciliation (`transaction_submitted=false`, `upload_performed=false`); inspects existing `tx_id` without ever creating or broadcasting a new ETH transfer.
  - `-AuthorizeDevnetFunding`: Isolated Sepolia -> Irys Devnet funding workflow (`backend/irys_bridge/fund.mjs`); persists `PREFLIGHT` -> `PREPARED` -> `BROADCAST_PENDING` (with deterministic `tx_id` from `createTx` stored atomically with `fsync` + `os.replace` **before** `sendTx`) -> `BROADCAST` -> `CONFIRMATION_PENDING` -> `CONFIRMED` -> `REGISTRATION_PENDING` -> `FUNDED`. Enforces `IRYS_FUNDING_MAX_WEI` cap, `IRYS_FUNDING_AUTHORIZED=true` + `IRYS_FUNDING_UNLOCK=true`, Devnet-only policy (`IRYS_ALLOW_MAINNET=false`), and lockfile concurrency protection (stale locks require explicit PID ownership verification via `clear_stale_lock`, never age-based auto-deletion). Remains hard-locked (`unlock_execution=false`) in qualification scripts.
  - `-PrepareOnly`: Generates `PROOFSTACK_AI_IRYS_DEVNET_QUALIFICATION` synthetic payload, SHA-256, and idempotency key without submitting.
  - `-InspectState`: Read-only inspection of `backend/data/irys_qualification_state.json` for unknown-outcome recovery.
  - `-RecoverState`: Read-only gateway verification of an existing recorded `transaction_id` without submitting a new upload.
  - `-AuthorizeDevnetUpload`: Separately authorized single synthetic Devnet upload + gateway SHA-256 verification (`0=PASS`, `1=FAIL`, `2=BLOCKED`, `3=UNKNOWN_OUTCOME`).
- **Execution Stages:**
  - `PREPARE_ONLY` (`preview_artifact` / `prepare_upload`): Generates sanitized manifest v2.0, SHA-256, and stable idempotency key; never signs or submits.
  - `READ_ONLY_VERIFY` (`probe_rpc_status` / `assess_funding` / `verify_transaction`): Read-only `eth_chainId` (`0xaa36a7`), price/balance check, or pinned-IP gateway GET SHA-256 check; never signs or submits.
  - `LIVE_UPLOAD` (`upload_approved_manifest` / `-AuthorizeDevnetUpload`): Remains disabled by default (`IRYS_ENABLED=false`) until explicitly authorized with a dedicated funded Devnet signer.

## Known Limitations (`IRYS_LIMITATIONS.md`)
- Irys Devnet retains uploads for ~60 days (not permanent mainnet storage).
- No dedicated wallet is configured in this environment; real on-chain upload remains `BLOCKED / NOT EXECUTED`.
- Real PostgreSQL execution of `0010_phase_irys_composite_fk` (`test_postgres_irys_composite_fk_when_configured`) is `BLOCKED` unless `TEST_POSTGRES_URL` and `ALLOW_DESTRUCTIVE_TEST_DB=true` target an explicitly authorized disposable test DB already migrated to `0010_phase_irys_composite_fk` (verified locally on SQLite via `PRAGMA foreign_keys=ON` and `PRAGMA foreign_key_list` with zero `SAWarning`s; local SQLite qualification does not prove real PostgreSQL execution; backend `tests/conftest.py` isolates unit tests from inherited shell LLM/DB env vars).
- Irys gateway read-back eliminates DNS rebinding TOCTOU via `_PinnedIPNetworkBackend` + `_PinnedIPHTTPTransport` (`trust_env=False`), connecting sockets directly to validated public IPs while preserving TLS SNI and `Host` headers.
- Local `@iqidis/blackboard-mcp` remains a local JSON Blackboard for agent coordination, separate from `@irys/upload` Datachain manifest exports.
