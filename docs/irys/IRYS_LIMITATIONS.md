# Irys Datachain Limitations

1. **No Wallet Configured:** `IRYS_SIGNER_PRIVATE_KEY` and `IRYS_RPC_URL` are unset; real Irys Devnet uploads are `BLOCKED`.
2. **Devnet Retention:** Official Irys Devnet retains data for approximately 60 days.
3. **Mainnet Disabled by Default:** `IRYS_ALLOW_MAINNET=false` prevents accidental funded mainnet transactions.
4. **Local Blackboard Separation:** `@iqidis/blackboard-mcp` writes local `.blackboard/<id>/state.json` files and does not write to Irys Datachain.
