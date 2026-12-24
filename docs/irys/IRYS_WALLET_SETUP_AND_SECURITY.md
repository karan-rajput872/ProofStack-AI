# Irys Wallet Setup and Security Guide

> **Critical Security Rule:** Never paste your private key, seed phrase, or recovery phrase into chat, source code, `NEXT_PUBLIC_*` frontend variables, or Git.

## 1. Why a Dedicated Wallet is Required
- Use a brand-new, dedicated EVM wallet strictly for ProofStack AI's Irys integration.
- **Never use a personal wallet** holding real funds or unrelated assets.
- For **Irys Devnet**, fund only with free testnet faucet tokens (e.g., Sepolia ETH). Mainnet uploads are disabled by default (`IRYS_ALLOW_MAINNET=false`).
- Note that public Irys uploads can be retrieved publicly via `https://gateway.irys.xyz/<txId>`.

## 2. Backend-Only Environment Configuration
Set these variables only in your local PowerShell session or server secret manager (Render Dashboard):
```powershell
$env:IRYS_ENABLED = "true"
$env:IRYS_NETWORK = "devnet"
$env:IRYS_TOKEN = "ethereum"
$env:IRYS_RPC_URL = "https://sepolia.infura.io/v3/<your-rpc-project-id>"
$env:IRYS_SIGNER_PRIVATE_KEY = "<your-dedicated-devnet-private-key>"
$env:IRYS_GATEWAY_URL = "https://gateway.irys.xyz"
$env:IRYS_ALLOW_MAINNET = "false"
```

## 3. Verifying Configuration Without Printing Secrets
```powershell
powershell -ExecutionPolicy Bypass -File scripts\qualify_irys_config.ps1
```

## 4. Compromised Key Rotation
If `IRYS_SIGNER_PRIVATE_KEY` is ever exposed:
1. Unset it immediately (`Remove-Item Env:IRYS_SIGNER_PRIVATE_KEY`) and set `IRYS_ENABLED=false`.
2. Generate a fresh dedicated wallet and update the secret in your backend secret manager.
