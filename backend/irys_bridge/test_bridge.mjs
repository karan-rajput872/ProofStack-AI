import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { Readable } from "node:stream";
import { readBoundedStream, sanitizeBridgeError, validateBridgeInput } from "./upload.mjs";
import { runAssessment, validateAssessmentInput } from "./assess.mjs";
import { runFundingWorkflow, validateFundingInput } from "./fund.mjs";
import {
  deriveEthereumAddress,
  inspectEnvWallet,
  isValidSecp256k1Key,
  writeDevnetWalletToEnv,
} from "../../scripts/create_irys_devnet_wallet.mjs";

const BASE = {
  privateKey: "0x" + "a".repeat(64),
  rpcUrl: "https://sepolia.example.com/v3/demo",
  network: "devnet",
  token: "ethereum",
  allowMainnet: false,
  payloadLength: 128,
  maxBytes: 1024,
  tagsJson: JSON.stringify([{ name: "App-Name", value: "ProofStack-AI" }]),
};

test("accepts valid devnet input", () => {
  const res = validateBridgeInput(BASE);
  assert.equal(res.ok, true);
  assert.equal(res.network, "devnet");
});

test("blocks mainnet unless IRYS_ALLOW_MAINNET is true", () => {
  const blocked = validateBridgeInput({ ...BASE, network: "mainnet", allowMainnet: false });
  assert.equal(blocked.ok, false);
  assert.equal(blocked.errorCode, "mainnet_blocked");

  const allowed = validateBridgeInput({ ...BASE, network: "mainnet", allowMainnet: true });
  assert.equal(allowed.ok, true);
});

test("rejects invalid network, rpc, wallet format, oversized payload, and malformed tags", () => {
  assert.equal(validateBridgeInput({ ...BASE, network: "testnet" }).errorCode, "invalid_network");
  assert.equal(validateBridgeInput({ ...BASE, rpcUrl: "http://insecure.local" }).errorCode, "invalid_rpc");
  assert.equal(validateBridgeInput({ ...BASE, rpcUrl: "https://user:pass@rpc.example.com" }).errorCode, "invalid_rpc");
  assert.equal(validateBridgeInput({ ...BASE, rpcUrl: "https://localhost:8545" }).errorCode, "invalid_rpc");
  assert.equal(validateBridgeInput({ ...BASE, privateKey: "not-a-hex-key" }).errorCode, "invalid_wallet");
  assert.equal(validateBridgeInput({ ...BASE, payloadLength: 2048 }).errorCode, "payload_too_large");
  assert.equal(validateBridgeInput({ ...BASE, tagsJson: "{bad" }).errorCode, "invalid_tags");
});

test("redacts private keys and rpc urls from stderr diagnostics", () => {
  const fakeKey = "0x" + "b".repeat(64);
  const fakeRpc = "https://rpc.example.com/secret-token";
  const cleaned = sanitizeBridgeError(`Failed with ${fakeKey} at ${fakeRpc}`, [fakeKey, fakeRpc]);
  assert.equal(cleaned.includes(fakeKey), false);
  assert.equal(cleaned.includes(fakeRpc), false);
  assert.equal(cleaned.includes("[REDACTED]"), true);
});

test("rejects credential-like tag names and aborts oversized streaming stdin", async () => {
  const badTag = validateBridgeInput({
    ...BASE,
    tagsJson: JSON.stringify([{ name: "private-key", value: "nope" }]),
  });
  assert.equal(badTag.ok, false);
  assert.equal(badTag.errorCode, "invalid_tags");

  const bigStream = Readable.from([Buffer.alloc(600), Buffer.alloc(600)]);
  await assert.rejects(
    () => readBoundedStream(bigStream, 1024),
    (err) => err?.code === "payload_too_large",
  );
});

test("assess.mjs validates devnet assessment inputs and blocks mainnet", () => {
  const noWallet = validateAssessmentInput({ network: "devnet", token: "ethereum", payloadBytes: 512 });
  assert.equal(noWallet.ok, true);
  assert.equal(noWallet.hasWallet, false);

  const blockedMain = validateAssessmentInput({ network: "mainnet", allowMainnet: false, payloadBytes: 512 });
  assert.equal(blockedMain.ok, false);
  assert.equal(blockedMain.errorCode, "mainnet_blocked");

  const badWallet = validateAssessmentInput({ network: "devnet", privateKey: "bad", payloadBytes: 512 });
  assert.equal(badWallet.ok, false);
  assert.equal(badWallet.errorCode, "invalid_wallet");

  const badBytes = validateAssessmentInput({ network: "devnet", payloadBytes: 0 });
  assert.equal(badBytes.ok, false);
  assert.equal(badBytes.errorCode, "invalid_input");

  const badIdem = validateBridgeInput({ ...BASE, idempotencyKey: "bad" });
  assert.equal(badIdem.ok, false);
  assert.equal(badIdem.errorCode, "invalid_idempotency_key");

  const zeroKey = "0x" + "0".repeat(64);
  assert.equal(validateBridgeInput({ ...BASE, privateKey: zeroKey }).errorCode, "invalid_wallet");
});

test("assess.mjs handles price, balance, redirect, malformed response, and never calls fund/upload", async () => {
  const okPrice = await runAssessment(
    { IRYS_NETWORK: "devnet", IRYS_TOKEN: "ethereum", IRYS_PAYLOAD_BYTES: "256" },
    { fetchFn: async () => new Response("12345", { status: 200 }) },
  );
  assert.equal(okPrice.ok, true);
  assert.equal(okPrice.data.price_atomic, "12345");
  assert.equal(okPrice.data.funding_status, "BLOCKED_WALLET_NOT_CONFIGURED");
  assert.equal(okPrice.data.transaction_submitted, false);

  const badJson = await runAssessment(
    { IRYS_NETWORK: "devnet", IRYS_TOKEN: "ethereum", IRYS_PAYLOAD_BYTES: "256" },
    { fetchFn: async () => new Response("not-an-int", { status: 200 }) },
  );
  assert.equal(badJson.ok, false);
  assert.equal(badJson.error.error_code, "malformed_bundler_response");

  const redir = await runAssessment(
    { IRYS_NETWORK: "devnet", IRYS_TOKEN: "ethereum", IRYS_PAYLOAD_BYTES: "256" },
    { fetchFn: async () => new Response("", { status: 302 }) },
  );
  assert.equal(redir.ok, false);
  assert.equal(redir.error.error_code, "redirect_rejected");

  let fundCalled = false;
  let uploadCalled = false;
  const fakeKey = "0x" + "1".repeat(64);
  const insuff = await runAssessment(
    {
      IRYS_NETWORK: "devnet",
      IRYS_TOKEN: "ethereum",
      IRYS_PAYLOAD_BYTES: "256",
      IRYS_SIGNER_PRIVATE_KEY: fakeKey,
      IRYS_RPC_URL: "https://rpc.example.com",
    },
    {
      fetchFn: async (_url, opts) => {
        const body = JSON.parse(opts.body);
        if (body.method === "eth_chainId") {
          return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: "0xaa36a7" }), { status: 200 });
        }
        return new Response(JSON.stringify({ jsonrpc: "2.0", id: 2, result: "0xde0b6b3a7640000" }), { status: 200 });
      },
      sdkFactory: async () => ({
        address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
        getPrice: async () => ({ gte: () => false, toFixed: () => "1000", minus: (b) => ({ toFixed: () => String(1000 - Number(b.toFixed(0))) }) }),
        getBalance: async () => ({ gte: (p) => false, toFixed: () => "200" }),
        fund: async () => { fundCalled = true; },
        upload: async () => { uploadCalled = true; },
      }),
    },
  );
  assert.equal(insuff.ok, true);
  assert.equal(insuff.data.funding_status, "INSUFFICIENT_IRYS_BALANCE");
  assert.equal(insuff.data.funding_required_atomic, "800");
  assert.equal(insuff.data.sepolia_balance_wei, "1000000000000000000");
  assert.equal(fundCalled, false);
  assert.equal(uploadCalled, false);

  const wrongChain = await runAssessment(
    {
      IRYS_NETWORK: "devnet",
      IRYS_TOKEN: "ethereum",
      IRYS_PAYLOAD_BYTES: "256",
      IRYS_SIGNER_PRIVATE_KEY: fakeKey,
      IRYS_RPC_URL: "https://rpc.example.com",
    },
    {
      fetchFn: async () => new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: "0x1" }), { status: 200 }),
    },
  );
  assert.equal(wrongChain.ok, false);
  assert.equal(wrongChain.error.error_code, "wrong_chain_id");
});

test("wallet generator validates secp256k1 scalars, detects duplicates, preserves env, and writes atomically", () => {
  assert.equal(isValidSecp256k1Key("0x" + "0".repeat(64)), false);
  assert.equal(isValidSecp256k1Key("0x" + "f".repeat(64)), false); // >= curve order N
  assert.equal(isValidSecp256k1Key("0x" + "1".repeat(64)), true);
  assert.equal(deriveEthereumAddress("0x" + "1".repeat(64)), "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A");

  const dup = inspectEnvWallet("IRYS_SIGNER_PRIVATE_KEY=0x" + "1".repeat(64) + "\nIRYS_SIGNER_PRIVATE_KEY=0x" + "2".repeat(64));
  assert.equal(dup.status, "DUPLICATE_WALLET_KEYS");
  assert.equal(dup.wallet_configured, false);

  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "proofstack-wallet-"));
  try {
    const envFile = path.join(tmpDir, ".env");
    fs.writeFileSync(envFile, "IRYS_RPC_URL=https://rpc.example.com\nIRYS_ENABLED=false\n", "utf8");

    const w1 = writeDevnetWalletToEnv(envFile);
    assert.equal(w1.ok, true);
    assert.equal(w1.result.private_key_printed, false);
    assert.equal(JSON.stringify(w1).includes("0x" + "0".repeat(64)), false);

    const content1 = fs.readFileSync(envFile, "utf8");
    assert.equal(content1.includes("IRYS_RPC_URL=https://rpc.example.com"), true);
    assert.equal(inspectEnvWallet(content1).status, "CONFIGURED");

    // Refuses overwrite without --force
    const blocked = writeDevnetWalletToEnv(envFile, { force: false });
    assert.equal(blocked.ok, false);
    assert.equal(blocked.exitCode, 2);

    // --force creates verified backup
    const forced = writeDevnetWalletToEnv(envFile, { force: true });
    assert.equal(forced.ok, true);
    assert.equal(forced.result.backup_created, true);
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
});

test("fund.mjs enforces authorization, mainnet, chain ID, limits, gas, execution lock, and recovery states", async () => {
  const fakeKey = "0x" + "1".repeat(64);
  const rpcUrl = "https://sepolia.example.com/v3/secret-fund-token";
  const baseEnv = {
    IRYS_ENABLED: "true",
    IRYS_FUNDING_AUTHORIZED: "true",
    IRYS_NETWORK: "devnet",
    IRYS_TOKEN: "ethereum",
    IRYS_ALLOW_MAINNET: "false",
    IRYS_SIGNER_PRIVATE_KEY: fakeKey,
    IRYS_RPC_URL: rpcUrl,
    IRYS_PAYLOAD_BYTES: "256",
    IRYS_FUNDING_MAX_WEI: "100000",
    IRYS_FUNDING_UNLOCK: "false",
  };

  const bundlerAddr = "0x000000000000000000000000000000000000b001";

  // 1. Missing authorization / mainnet / invalid key / missing RPC / invalid max / malformed amount
  assert.equal((await runFundingWorkflow({ ...baseEnv, IRYS_FUNDING_AUTHORIZED: "false" })).status, "FUNDING_AUTHORIZATION_REQUIRED");
  assert.equal((await runFundingWorkflow({ ...baseEnv, IRYS_NETWORK: "mainnet" })).status, "MAINNET_BLOCKED");
  assert.equal((await runFundingWorkflow({ ...baseEnv, IRYS_ALLOW_MAINNET: "true" })).status, "MAINNET_BLOCKED");
  assert.equal((await runFundingWorkflow({ ...baseEnv, IRYS_SIGNER_PRIVATE_KEY: "bad" })).status, "INVALID_WALLET");
  assert.equal((await runFundingWorkflow({ ...baseEnv, IRYS_RPC_URL: "" })).status, "MISSING_RPC");
  assert.equal(validateFundingInput({ ...baseEnv, enabled: true, authorized: true, privateKey: fakeKey, rpcUrl, maxPrincipalWei: "0" }).errorCode, "INVALID_MAX_PRINCIPAL");
  assert.equal(validateFundingInput({ ...baseEnv, enabled: true, authorized: true, privateKey: fakeKey, rpcUrl, maxPrincipalWei: "1.5" }).errorCode, "INVALID_MAX_PRINCIPAL");
  assert.equal(validateFundingInput({ ...baseEnv, enabled: true, authorized: true, privateKey: fakeKey, rpcUrl, payloadBytes: "-5" }).errorCode, "INVALID_PAYLOAD_BYTES");

  // 2. Wrong chain ID
  const wrongChain = await runFundingWorkflow(baseEnv, {
    fetchFn: async () => new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: "0x1" }), { status: 200 }),
  });
  assert.equal(wrongChain.status, "FUNDING_FAILED");

  const mkFetch = (sepoliaHex) => async (_url, opts) => {
    const req = JSON.parse(opts.body);
    if (req.method === "eth_chainId") {
      return new Response(JSON.stringify({ jsonrpc: "2.0", id: 1, result: "0xaa36a7" }), { status: 200 });
    }
    return new Response(JSON.stringify({ jsonrpc: "2.0", id: 2, result: sepoliaHex }), { status: 200 });
  };

  // 3. Existing balance sufficient -> FUNDING_NOT_REQUIRED
  const already = await runFundingWorkflow(baseEnv, {
    fetchFn: mkFetch("0x10000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "500" }),
    }),
  });
  assert.equal(already.ok, true);
  assert.equal(already.status, "FUNDING_NOT_REQUIRED");
  assert.equal(already.transaction_submitted, false);

  // 4. Max principal exceeded
  const overMax = await runFundingWorkflow(
    { ...baseEnv, IRYS_FUNDING_MAX_WEI: "100" },
    {
      fetchFn: mkFetch("0x100000"),
      sdkFactory: async () => ({
        address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
        getPrice: async () => ({ toFixed: () => "500" }),
        getBalance: async () => ({ toFixed: () => "0" }),
      }),
    },
  );
  assert.equal(overMax.ok, false);
  assert.equal(overMax.transaction_submitted, false);

  // 5. Gas estimation failure
  const gasFail = await runFundingWorkflow(baseEnv, {
    fetchFn: mkFetch("0x100000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: { needsFee: true, getFee: async () => { throw new Error(`gas err ${rpcUrl}`); } },
      },
    }),
  });
  assert.equal(gasFail.status, "FUNDING_FAILED");
  assert.equal(gasFail.error.includes("secret-fund-token"), false);

  // 6. Insufficient Sepolia ETH for principal + gas
  const lowSepolia = await runFundingWorkflow(baseEnv, {
    fetchFn: mkFetch("0x64"), // 100 wei
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: { needsFee: true, getFee: async () => ({ toFixed: () => "200" }) },
      },
    }),
  });
  assert.equal(lowSepolia.status, "FUNDING_FAILED");
  assert.equal(lowSepolia.total_required_sepolia_wei, "740"); // 500 + 200 + 40 (20% margin)

  // 7. Hard execution lock prevents broadcast when IRYS_FUNDING_UNLOCK != true
  const locked = await runFundingWorkflow(baseEnv, {
    fetchFn: mkFetch("0x10000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: { needsFee: true, getFee: async () => ({ toFixed: () => "200" }) },
      },
    }),
  });
  assert.equal(locked.status, "FUNDING_READY");
  assert.equal(locked.transaction_submitted, false);

  // 7b. Failure during createTx -> sendTx is NEVER called
  const unlockedEnv = { ...baseEnv, IRYS_FUNDING_UNLOCK: "true" };
  let sendCalledOnCreateFail = false;
  const createFail = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => { throw new Error("createTx failed"); },
          sendTx: async () => { sendCalledOnCreateFail = true; return "0xnever"; },
        },
      },
    }),
  });
  assert.equal(createFail.status, "FUNDING_FAILED");
  assert.equal(createFail.transaction_submitted, false);
  assert.equal(sendCalledOnCreateFail, false);

  // 7c. Pre-broadcast persistence failure -> sendTx is NEVER called
  let sendCalledOnPersistFail = false;
  const prePersistFail = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    onPreBroadcast: async () => { throw new Error("disk write failed"); },
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => ({ txId: "0xtxpre000", tx: "0xsigned" }),
          sendTx: async () => { sendCalledOnPersistFail = true; return "0xtxpre000"; },
        },
      },
    }),
  });
  assert.equal(prePersistFail.status, "FUNDING_FAILED");
  assert.equal(prePersistFail.transaction_submitted, false);
  assert.equal(sendCalledOnPersistFail, false);

  // 7d. Broadcast accepted/response lost (sendTx throws after pre-broadcast persisted txId) -> FUNDING_OUTCOME_UNKNOWN with tx_id
  let prePersistedTxId = null;
  const sendLost = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    onPreBroadcast: async ({ txId }) => { prePersistedTxId = txId; },
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => ({ txId: "0xtxlost111", tx: "0xsigned" }),
          sendTx: async () => { throw new Error("socket hang up after broadcast"); },
        },
      },
    }),
  });
  assert.equal(prePersistedTxId, "0xtxlost111");
  assert.equal(sendLost.status, "FUNDING_OUTCOME_UNKNOWN");
  assert.equal(sendLost.tx_id, "0xtxlost111");

  // 8. Broadcast success + confirmation timeout / false -> FUNDING_OUTCOME_UNKNOWN with tx_id preserved
  const confTimeout = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        confirmationPoll: async () => undefined,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => ({ txId: "0xtxhash123", tx: "0xsigned" }),
          sendTx: async () => "0xtxhash123",
        },
      },
    }),
  });
  assert.equal(confTimeout.status, "FUNDING_OUTCOME_UNKNOWN");
  assert.equal(confTimeout.tx_id, "0xtxhash123");

  // 9. Broadcast success + bundler registration failure -> FUNDING_RECONCILIATION_REQUIRED with tx_id preserved
  const regFail = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        confirmationPoll: async () => true,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => ({ txId: "0xtxhash456", tx: "0xsigned" }),
          sendTx: async () => "0xtxhash456",
        },
      },
      funder: {
        submitFundTransaction: async () => { throw new Error("bundler 503"); },
      },
    }),
  });
  assert.equal(regFail.status, "FUNDING_RECONCILIATION_REQUIRED");
  assert.equal(regFail.tx_id, "0xtxhash456");

  // 10. Full mocked funding success -> FUNDED
  const statesSeen = [];
  const okFund = await runFundingWorkflow(unlockedEnv, {
    fetchFn: mkFetch("0x10000"),
    onStateChange: async ({ status }) => { statesSeen.push(status); },
    sdkFactory: async () => ({
      address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
      getPrice: async () => ({ toFixed: () => "500" }),
      getBalance: async () => ({ toFixed: () => "0" }),
      utils: {
        getBundlerAddress: async () => bundlerAddr,
        confirmationPoll: async () => true,
        tokenConfig: {
          needsFee: true,
          getFee: async () => ({ toFixed: () => "200" }),
          createTx: async () => ({ txId: "0xtxhash789", tx: "0xsigned" }),
          sendTx: async () => "0xtxhash789",
        },
      },
      funder: {
        submitFundTransaction: async () => ({ status: 200 }),
      },
    }),
  });
  assert.equal(okFund.ok, true);
  assert.equal(okFund.status, "FUNDED");
  assert.equal(okFund.tx_id, "0xtxhash789");
  assert.deepEqual(statesSeen, ["PREPARED", "BROADCAST_PENDING", "BROADCAST", "CONFIRMATION_PENDING", "CONFIRMED", "REGISTRATION_PENDING", "FUNDED"]);

  // 11. Dry-run mode forces execution lock, reports bundler_recipient & remaining_sepolia_balance_wei, and NEVER calls tx methods
  const dryRunRes = await runFundingWorkflow(
    { ...baseEnv, IRYS_ENABLED: "false", IRYS_FUNDING_AUTHORIZED: "false", IRYS_FUNDING_UNLOCK: "true", IRYS_FUNDING_DRY_RUN: "true" },
    {
      fetchFn: mkFetch("0x10000"), // 65536 wei
      sdkFactory: async () => ({
        address: "0x19E7E376E7C213B7E7e7e46cc70A5dD086DAff2A",
        getPrice: async () => ({ toFixed: () => "500" }),
        getBalance: async () => ({ toFixed: () => "0" }),
        fund: async () => { throw new Error("fund() must never be called in dry-run"); },
        utils: {
          getBundlerAddress: async () => bundlerAddr,
          confirmationPoll: async () => { throw new Error("confirmationPoll must never be called in dry-run"); },
          tokenConfig: {
            needsFee: true,
            getFee: async () => ({ toFixed: () => "200" }),
            createTx: async () => { throw new Error("createTx must never be called in dry-run"); },
            sendTx: async () => { throw new Error("sendTx must never be called in dry-run"); },
          },
        },
        funder: {
          submitFundTransaction: async () => { throw new Error("submitFundTransaction must never be called in dry-run"); },
        },
      }),
    },
  );
  assert.equal(dryRunRes.ok, true);
  assert.equal(dryRunRes.dry_run, true);
  assert.equal(dryRunRes.status, "FUNDING_READY");
  assert.equal(dryRunRes.bundler_recipient, bundlerAddr);
  assert.equal(dryRunRes.gas_safety_margin_wei, "40");
  assert.equal(dryRunRes.total_required_sepolia_wei, "740");
  assert.equal(dryRunRes.remaining_sepolia_balance_wei, String(65536 - 740));
  assert.equal(dryRunRes.transaction_submitted, false);
});
