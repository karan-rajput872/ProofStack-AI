import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { Uploader } from "@irys/upload";
import { Ethereum } from "@irys/upload-ethereum";
import { sanitizeBridgeError } from "./upload.mjs";

const ETH_PRIVKEY_RE = /^(0x)?([0-9a-fA-F]{64})$/;
const ETH_ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/;
const SECP256K1_N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const INTEGER_STR_RE = /^[0-9]+$/;
const DEFAULT_MAX_FUNDING_WEI = 10_000_000_000_000_000n; // 0.01 Sepolia ETH
const GAS_SAFETY_MARGIN_PCT = 20n; // 20% documented L1 gas fluctuation margin
const RPC_TIMEOUT_MS = 10000;

function persistStatePatch(stateFilePath, patch) {
  if (!stateFilePath) return;
  const raw = fs.existsSync(stateFilePath)
    ? JSON.parse(fs.readFileSync(stateFilePath, "utf8"))
    : { current: null, history: [] };
  if (!raw.current || typeof raw.current !== "object") {
    throw new Error("No active funding operation in state file.");
  }
  const now = new Date().toISOString();
  Object.assign(raw.current, patch, { updated_at: now });
  const tmp = `${stateFilePath}.tmp.${process.pid}`;
  fs.writeFileSync(tmp, JSON.stringify(raw, null, 2) + "\n", "utf8");
  fs.renameSync(tmp, stateFilePath);
}

export function parseStrictPositiveBigInt(value, fieldName) {
  const s = String(value ?? "").trim();
  if (!INTEGER_STR_RE.test(s)) {
    throw new Error(`${fieldName} must be a non-negative integer in atomic wei.`);
  }
  return BigInt(s);
}

export function validateFundingInput({
  enabled = false,
  authorized = false,
  dryRun = false,
  network = "devnet",
  token = "ethereum",
  allowMainnet = false,
  privateKey = "",
  rpcUrl = "",
  payloadBytes = 1024,
  maxPrincipalWei = String(DEFAULT_MAX_FUNDING_WEI),
  executionUnlocked = false,
}) {
  if (!dryRun && !authorized) {
    return { ok: false, exitCode: 2, errorCode: "FUNDING_AUTHORIZATION_REQUIRED", message: "Explicit funding authorization is required." };
  }
  if (!dryRun && !enabled) {
    return { ok: false, exitCode: 2, errorCode: "IRYS_DISABLED", message: "IRYS_ENABLED=true is required for funding." };
  }
  const cleanNet = String(network || "devnet").trim().toLowerCase();
  const cleanToken = String(token || "ethereum").trim().toLowerCase();
  if (cleanNet !== "devnet") {
    return { ok: false, exitCode: 2, errorCode: "MAINNET_BLOCKED", message: "Funding is restricted to devnet only." };
  }
  if (allowMainnet) {
    return { ok: false, exitCode: 2, errorCode: "MAINNET_BLOCKED", message: "IRYS_ALLOW_MAINNET must be false." };
  }
  if (cleanToken !== "ethereum") {
    return { ok: false, exitCode: 1, errorCode: "INVALID_TOKEN", message: `Unsupported IRYS_TOKEN: ${cleanToken}` };
  }
  const keyMatch = ETH_PRIVKEY_RE.exec(String(privateKey || "").trim());
  if (!keyMatch || BigInt("0x" + keyMatch[2]) < 1n || BigInt("0x" + keyMatch[2]) >= SECP256K1_N) {
    return { ok: false, exitCode: 1, errorCode: "INVALID_WALLET", message: "IRYS_SIGNER_PRIVATE_KEY is missing or invalid." };
  }
  let parsedRpc;
  try {
    parsedRpc = new URL(String(rpcUrl || "").trim());
  } catch {
    return { ok: false, exitCode: 2, errorCode: "MISSING_RPC", message: "IRYS_RPC_URL is missing or invalid." };
  }
  const host = parsedRpc.hostname.toLowerCase();
  if (
    parsedRpc.protocol !== "https:" ||
    parsedRpc.username ||
    parsedRpc.password ||
    host === "localhost" ||
    host.endsWith(".localhost") ||
    host.endsWith(".local") ||
    host.endsWith(".internal")
  ) {
    return { ok: false, exitCode: 1, errorCode: "INVALID_RPC", message: "IRYS_RPC_URL must be a public https:// URL without credentials." };
  }
  const bytesInt = Number.parseInt(String(payloadBytes), 10);
  if (!Number.isInteger(bytesInt) || bytesInt <= 0 || bytesInt > 10 * 1024 * 1024) {
    return { ok: false, exitCode: 1, errorCode: "INVALID_PAYLOAD_BYTES", message: "IRYS_PAYLOAD_BYTES must be between 1 and 10485760." };
  }
  let maxWei;
  try {
    maxWei = parseStrictPositiveBigInt(maxPrincipalWei, "IRYS_FUNDING_MAX_WEI");
  } catch (err) {
    return { ok: false, exitCode: 1, errorCode: "INVALID_MAX_PRINCIPAL", message: err.message };
  }
  if (maxWei <= 0n) {
    return { ok: false, exitCode: 1, errorCode: "INVALID_MAX_PRINCIPAL", message: "IRYS_FUNDING_MAX_WEI must be > 0." };
  }
  return {
    ok: true,
    dryRun: Boolean(dryRun),
    network: cleanNet,
    token: cleanToken,
    rpcUrl: parsedRpc.toString(),
    privateKey: "0x" + keyMatch[2].toLowerCase(),
    payloadBytes: bytesInt,
    maxPrincipalWei: maxWei,
    executionUnlocked: dryRun ? false : Boolean(executionUnlocked),
  };
}

async function rpcPost(fetchFn, rpcUrl, method, params = [], id = 1) {
  const res = await fetchFn(rpcUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", method, params, id }),
    redirect: "error",
    signal: AbortSignal.timeout(RPC_TIMEOUT_MS),
  });
  if (!res.ok) {
    throw new Error(`RPC HTTP ${res.status}`);
  }
  const text = await res.text();
  if (Buffer.byteLength(text, "utf8") > 65536) {
    throw new Error("RPC response exceeded maximum size.");
  }
  return JSON.parse(text);
}

/**
 * Assess and optionally execute ONE Devnet funding transfer.
 * Hard execution lock prevents broadcast unless executionUnlocked === true.
 * Never logs or returns private keys or RPC URLs.
 */
export async function runFundingWorkflow(
  envInput,
  {
    fetchFn = fetch,
    sdkFactory = null,
    onPreBroadcast = null,
    onBroadcast = null,
    onStateChange = null,
  } = {},
) {
  const stateFilePath = envInput.IRYS_FUNDING_STATE_FILE ? String(envInput.IRYS_FUNDING_STATE_FILE).trim() : "";
  const emitState = async (status, extra = {}) => {
    persistStatePatch(stateFilePath, { status, ...extra });
    if (typeof onStateChange === "function") {
      await onStateChange({ status, ...extra });
    }
  };
  const dryRun = envInput.IRYS_FUNDING_DRY_RUN === "true";
  const check = validateFundingInput({
    enabled: envInput.IRYS_ENABLED === "true",
    authorized: envInput.IRYS_FUNDING_AUTHORIZED === "true",
    dryRun,
    network: envInput.IRYS_NETWORK || "devnet",
    token: envInput.IRYS_TOKEN || "ethereum",
    allowMainnet: envInput.IRYS_ALLOW_MAINNET === "true",
    privateKey: envInput.IRYS_SIGNER_PRIVATE_KEY || "",
    rpcUrl: envInput.IRYS_RPC_URL || "",
    payloadBytes: envInput.IRYS_PAYLOAD_BYTES || "1024",
    maxPrincipalWei: envInput.IRYS_FUNDING_MAX_WEI || String(DEFAULT_MAX_FUNDING_WEI),
    executionUnlocked: envInput.IRYS_FUNDING_UNLOCK === "true",
  });
  if (!check.ok) {
    return { ok: false, exitCode: check.exitCode, status: check.errorCode, error: check.message, transaction_submitted: false };
  }

  // 1. Verify Sepolia chain ID
  let chainBody;
  try {
    chainBody = await rpcPost(fetchFn, check.rpcUrl, "eth_chainId", [], 1);
  } catch (err) {
    return {
      ok: false,
      exitCode: 1,
      status: "FUNDING_FAILED",
      error: sanitizeBridgeError(`RPC chain check failed: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: false,
    };
  }
  const chainId = String(chainBody?.result || "").toLowerCase();
  if (chainId !== "0xaa36a7") {
    return {
      ok: false,
      exitCode: 1,
      status: check.dryRun ? "INVALID_CHAIN" : "FUNDING_FAILED",
      detail_status: "INVALID_CHAIN",
      error: `Expected Sepolia chainId 0xaa36a7, got ${chainId || "unknown"}.`,
      transaction_submitted: false,
    };
  }

  // 2. Initialize Devnet SDK
  const irys = sdkFactory
    ? await sdkFactory({ privateKey: check.privateKey, rpcUrl: check.rpcUrl, network: "devnet" })
    : await Uploader(Ethereum).withWallet(check.privateKey).withRpc(check.rpcUrl).devnet();

  const address = irys.address;
  if (!address) {
    return { ok: false, exitCode: 1, status: "FUNDING_FAILED", error: "SDK did not expose wallet address.", transaction_submitted: false };
  }

  // 3. Recheck current Irys Devnet price & loaded balance immediately before funding
  const [priceBn, balanceBn] = await Promise.all([
    irys.getPrice(check.payloadBytes),
    irys.getBalance(),
  ]);
  const priceWei = parseStrictPositiveBigInt(priceBn.toFixed(0), "price_atomic");
  const irysBalanceWei = parseStrictPositiveBigInt(balanceBn.toFixed(0), "balance_atomic");
  const shortfallWei = priceWei > irysBalanceWei ? priceWei - irysBalanceWei : 0n;

  // Query Sepolia L1 balance
  const l1BalBody = await rpcPost(fetchFn, check.rpcUrl, "eth_getBalance", [address, "latest"], 2);
  if (typeof l1BalBody?.result !== "string" || !l1BalBody.result.startsWith("0x")) {
    return { ok: false, exitCode: 1, status: "FUNDING_FAILED", error: "Failed to read Sepolia L1 balance.", transaction_submitted: false };
  }
  const sepoliaBalanceWei = BigInt(l1BalBody.result);

  if (shortfallWei === 0n) {
    return {
      ok: true,
      exitCode: 0,
      status: "FUNDING_NOT_REQUIRED",
      dry_run: check.dryRun,
      already_funded: true,
      address,
      chain_id: chainId,
      payload_bytes: check.payloadBytes,
      max_principal_wei: check.maxPrincipalWei.toString(10),
      sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      irys_balance_wei: irysBalanceWei.toString(10),
      irys_balance_status: "IRYS_BALANCE_SUFFICIENT",
      sepolia_balance_status: "SEPOLIA_BALANCE_SUFFICIENT",
      price_wei: priceWei.toString(10),
      shortfall_wei: "0",
      proposed_principal_wei: "0",
      estimated_gas_wei: "0",
      gas_safety_margin_wei: "0",
      total_required_sepolia_wei: "0",
      remaining_sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      transaction_submitted: false,
    };
  }

  let principalWei = shortfallWei;
  if (envInput.IRYS_AUTHORIZED_PRINCIPAL_WEI && String(envInput.IRYS_AUTHORIZED_PRINCIPAL_WEI).trim()) {
    try {
      principalWei = parseStrictPositiveBigInt(envInput.IRYS_AUTHORIZED_PRINCIPAL_WEI, "IRYS_AUTHORIZED_PRINCIPAL_WEI");
    } catch (err) {
      return { ok: false, exitCode: 1, status: "FUNDING_FAILED", error: err.message, transaction_submitted: false };
    }
    if (principalWei < shortfallWei) {
      return {
        ok: false,
        exitCode: 2,
        status: "FUNDING_ABORTED_PRE_BROADCAST",
        error: `Authorized principal (${principalWei} wei) is less than current shortfall (${shortfallWei} wei).`,
        transaction_submitted: false,
      };
    }
  }

  if (principalWei > check.maxPrincipalWei) {
    return {
      ok: false,
      exitCode: 1,
      status: check.dryRun ? "FUNDING_CAP_EXCEEDED" : "FUNDING_FAILED",
      detail_status: "FUNDING_CAP_EXCEEDED",
      error: `Required funding principal (${principalWei} wei) exceeds max allowed (${check.maxPrincipalWei} wei).`,
      address,
      chain_id: chainId,
      payload_bytes: check.payloadBytes,
      max_principal_wei: check.maxPrincipalWei.toString(10),
      sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      irys_balance_wei: irysBalanceWei.toString(10),
      irys_balance_status: "IRYS_BALANCE_INSUFFICIENT",
      price_wei: priceWei.toString(10),
      shortfall_wei: shortfallWei.toString(10),
      transaction_submitted: false,
    };
  }

  // 4. Independently estimate L1 gas cost for funding principal + 20% documented safety margin
  let bundlerTo;
  let estimatedGasWei;
  try {
    bundlerTo = await irys.utils.getBundlerAddress("ethereum");
    if (!ETH_ADDRESS_RE.test(String(bundlerTo || ""))) {
      return {
        ok: false,
        exitCode: 1,
        status: check.dryRun ? "INVALID_BUNDLER" : "FUNDING_FAILED",
        detail_status: "INVALID_BUNDLER",
        error: "Invalid bundler destination address returned by SDK.",
        transaction_submitted: false,
      };
    }
    const c = irys.utils.tokenConfig;
    if (c?.needsFee && typeof c.getFee === "function") {
      const feeBn = await c.getFee(principalWei.toString(10), bundlerTo, 1.0);
      estimatedGasWei = parseStrictPositiveBigInt(feeBn.toFixed ? feeBn.toFixed(0) : feeBn.toString(), "estimated_gas");
    } else {
      const gasHex = await rpcPost(
        fetchFn,
        check.rpcUrl,
        "eth_estimateGas",
        [{ from: address, to: bundlerTo, value: "0x" + principalWei.toString(16) }],
        3,
      );
      const gpHex = await rpcPost(fetchFn, check.rpcUrl, "eth_gasPrice", [], 4);
      estimatedGasWei = BigInt(gasHex.result) * BigInt(gpHex.result);
    }
  } catch (err) {
    return {
      ok: false,
      exitCode: 1,
      status: check.dryRun ? "GAS_ESTIMATION_FAILED" : "FUNDING_FAILED",
      detail_status: "GAS_ESTIMATION_FAILED",
      error: sanitizeBridgeError(`Gas estimation failed: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: false,
    };
  }

  const gasSafetyMarginWei = (estimatedGasWei * GAS_SAFETY_MARGIN_PCT) / 100n;
  const totalRequiredSepoliaWei = principalWei + estimatedGasWei + gasSafetyMarginWei;
  if (sepoliaBalanceWei < totalRequiredSepoliaWei) {
    return {
      ok: false,
      exitCode: 2,
      status: check.dryRun ? "INSUFFICIENT_SEPOLIA_BALANCE" : "FUNDING_FAILED",
      detail_status: "SEPOLIA_BALANCE_INSUFFICIENT",
      error: `Insufficient Sepolia ETH: have ${sepoliaBalanceWei} wei, need ${totalRequiredSepoliaWei} wei (principal + gas + 20% margin).`,
      address,
      chain_id: chainId,
      payload_bytes: check.payloadBytes,
      max_principal_wei: check.maxPrincipalWei.toString(10),
      sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      irys_balance_wei: irysBalanceWei.toString(10),
      irys_balance_status: "IRYS_BALANCE_INSUFFICIENT",
      sepolia_balance_status: "SEPOLIA_BALANCE_INSUFFICIENT",
      price_wei: priceWei.toString(10),
      shortfall_wei: shortfallWei.toString(10),
      proposed_principal_wei: principalWei.toString(10),
      bundler_recipient: bundlerTo,
      estimated_gas_wei: estimatedGasWei.toString(10),
      gas_safety_margin_wei: gasSafetyMarginWei.toString(10),
      total_required_sepolia_wei: totalRequiredSepoliaWei.toString(10),
      transaction_submitted: false,
    };
  }

  // 5. Hard execution lock guard (prevents accidental broadcast during qualification/testing/dry-run)
  const remainingSepoliaWei = sepoliaBalanceWei - totalRequiredSepoliaWei;
  if (check.dryRun) {
    return {
      ok: true,
      exitCode: 0,
      status: "FUNDING_READY",
      dry_run: true,
      address,
      chain_id: chainId,
      payload_bytes: check.payloadBytes,
      max_principal_wei: check.maxPrincipalWei.toString(10),
      sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      irys_balance_wei: irysBalanceWei.toString(10),
      irys_balance_status: "IRYS_BALANCE_INSUFFICIENT",
      sepolia_balance_status: "SEPOLIA_BALANCE_SUFFICIENT",
      price_wei: priceWei.toString(10),
      shortfall_wei: shortfallWei.toString(10),
      proposed_principal_wei: principalWei.toString(10),
      bundler_recipient: bundlerTo,
      estimated_gas_wei: estimatedGasWei.toString(10),
      gas_safety_margin_wei: gasSafetyMarginWei.toString(10),
      total_required_sepolia_wei: totalRequiredSepoliaWei.toString(10),
      remaining_sepolia_balance_wei: remainingSepoliaWei.toString(10),
      transaction_submitted: false,
    };
  }
  if (!check.executionUnlocked) {
    return {
      ok: false,
      exitCode: 2,
      status: "FUNDING_READY",
      error: "Execution hard-locked (IRYS_FUNDING_UNLOCK!=true). Assessment passed without broadcasting.",
      address,
      chain_id: chainId,
      sepolia_balance_wei: sepoliaBalanceWei.toString(10),
      irys_balance_wei: irysBalanceWei.toString(10),
      price_wei: priceWei.toString(10),
      shortfall_wei: shortfallWei.toString(10),
      proposed_principal_wei: principalWei.toString(10),
      bundler_recipient: bundlerTo,
      estimated_gas_wei: estimatedGasWei.toString(10),
      gas_safety_margin_wei: gasSafetyMarginWei.toString(10),
      total_required_sepolia_wei: totalRequiredSepoliaWei.toString(10),
      remaining_sepolia_balance_wei: remainingSepoliaWei.toString(10),
      transaction_submitted: false,
    };
  }

  // 5b. Optional exact-match authorization guards (abort before createTx/sendTx if anything differs)
  const expectedPrincipal = envInput.IRYS_EXPECTED_PRINCIPAL_WEI ? String(envInput.IRYS_EXPECTED_PRINCIPAL_WEI).trim() : "";
  if (expectedPrincipal && principalWei.toString(10) !== expectedPrincipal) {
    return {
      ok: false,
      exitCode: 2,
      status: "FUNDING_ABORTED_PRE_BROADCAST",
      error: `Authorized principal mismatch: expected ${expectedPrincipal} wei, got ${principalWei.toString(10)} wei.`,
      transaction_submitted: false,
    };
  }
  const expectedRecipient = envInput.IRYS_EXPECTED_RECIPIENT ? String(envInput.IRYS_EXPECTED_RECIPIENT).trim().toLowerCase() : "";
  if (expectedRecipient && String(bundlerTo).toLowerCase() !== expectedRecipient) {
    return {
      ok: false,
      exitCode: 2,
      status: "FUNDING_ABORTED_PRE_BROADCAST",
      error: `Authorized bundler recipient mismatch: expected ${expectedRecipient}, got ${bundlerTo}.`,
      transaction_submitted: false,
    };
  }

  // 6. Crash-safe pre-broadcast persistence -> L1 broadcast -> confirmationPoll -> bundler registration
  const c = irys.utils.tokenConfig;
  let txId = null;
  let built;
  try {
    await emitState("PREPARED", {
      address,
      bundler_to: bundlerTo,
      requested_principal_wei: principalWei.toString(10),
      estimated_gas_wei: estimatedGasWei.toString(10),
    });
    built = await c.createTx(principalWei.toString(10), bundlerTo, estimatedGasWei.toString(10));
    if (!built?.tx || !built?.txId) {
      await emitState("FUNDING_FAILED", { error: "createTx did not return signed tx and txId." });
      return {
        ok: false,
        exitCode: 1,
        status: "FUNDING_FAILED",
        error: "createTx did not return signed tx and txId.",
        transaction_submitted: false,
      };
    }
    txId = String(built.txId);
    // Persist txId BEFORE sendTx so crash during/after sendTx is always recoverable
    await emitState("BROADCAST_PENDING", {
      tx_id: txId,
      nonce: built.nonce ?? null,
    });
    if (typeof onPreBroadcast === "function") {
      await onPreBroadcast({
        txId,
        nonce: built.nonce ?? null,
        address,
        bundlerTo,
        principalWei: principalWei.toString(10),
        estimatedGasWei: estimatedGasWei.toString(10),
      });
    }
  } catch (err) {
    // Failure before sendTx -> safe to abort with transaction_submitted: false
    try {
      await emitState("FUNDING_FAILED", { error: sanitizeBridgeError(err?.message || "Pre-broadcast failed", [check.privateKey, check.rpcUrl]) });
    } catch {
      // ignore secondary persistence error
    }
    return {
      ok: false,
      exitCode: 1,
      status: "FUNDING_FAILED",
      error: sanitizeBridgeError(`Pre-broadcast preparation failed: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: false,
    };
  }

  try {
    const sendRes = await c.sendTx(built.tx);
    const resolvedTxId = String(txId || sendRes || "");
    txId = resolvedTxId;
    await emitState("BROADCAST", { tx_id: txId });
    if (typeof onBroadcast === "function") {
      await onBroadcast(txId);
    }
  } catch (err) {
    await emitState("FUNDING_OUTCOME_UNKNOWN", {
      tx_id: txId,
      confirmation_state: "UNKNOWN",
      error: sanitizeBridgeError(err?.message || "Broadcast failed", [check.privateKey, check.rpcUrl]),
    }).catch(() => {});
    return {
      ok: false,
      exitCode: 3,
      status: "FUNDING_OUTCOME_UNKNOWN",
      tx_id: txId,
      error: sanitizeBridgeError(`Funding broadcast outcome uncertain: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: true,
    };
  }

  // 7. Confirmation poll (note: @irys/upload-core confirmationPoll returns true on success, Error/false/undefined on timeout/failure)
  try {
    await emitState("CONFIRMATION_PENDING", { tx_id: txId, confirmation_state: "PENDING" });
    const confirmRes = await irys.utils.confirmationPoll(txId);
    if (confirmRes !== true) {
      await emitState("FUNDING_OUTCOME_UNKNOWN", {
        tx_id: txId,
        confirmation_state: "UNCONFIRMED",
        error: sanitizeBridgeError(`Confirmation uncertain: ${confirmRes?.message ?? confirmRes}`, [check.privateKey, check.rpcUrl]),
      }).catch(() => {});
      return {
        ok: false,
        exitCode: 3,
        status: "FUNDING_OUTCOME_UNKNOWN",
        tx_id: txId,
        error: sanitizeBridgeError(`Confirmation uncertain: ${confirmRes?.message ?? confirmRes}`, [check.privateKey, check.rpcUrl]),
        transaction_submitted: true,
      };
    }
    await emitState("CONFIRMED", { tx_id: txId, confirmation_state: "CONFIRMED" });
  } catch (err) {
    await emitState("FUNDING_OUTCOME_UNKNOWN", {
      tx_id: txId,
      confirmation_state: "UNKNOWN",
      error: sanitizeBridgeError(`Confirmation timed out: ${err?.message}`, [check.privateKey, check.rpcUrl]),
    }).catch(() => {});
    return {
      ok: false,
      exitCode: 3,
      status: "FUNDING_OUTCOME_UNKNOWN",
      tx_id: txId,
      error: sanitizeBridgeError(`Confirmation timed out: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: true,
    };
  }

  try {
    await emitState("REGISTRATION_PENDING", { tx_id: txId, bundler_registration_state: "PENDING" });
    await irys.funder.submitFundTransaction(txId);
    await emitState("FUNDED", { tx_id: txId, bundler_registration_state: "REGISTERED", error: "" });
  } catch (err) {
    await emitState("FUNDING_RECONCILIATION_REQUIRED", {
      tx_id: txId,
      confirmation_state: "CONFIRMED",
      bundler_registration_state: "FAILED",
      error: sanitizeBridgeError(`L1 confirmed but bundler registration failed: ${err?.message}`, [check.privateKey, check.rpcUrl]),
    }).catch(() => {});
    return {
      ok: false,
      exitCode: 3,
      status: "FUNDING_RECONCILIATION_REQUIRED",
      tx_id: txId,
      error: sanitizeBridgeError(`L1 confirmed but bundler registration failed: ${err?.message}`, [check.privateKey, check.rpcUrl]),
      transaction_submitted: true,
    };
  }

  return {
    ok: true,
    exitCode: 0,
    status: "FUNDED",
    tx_id: txId,
    address,
    chain_id: chainId,
    proposed_principal_wei: principalWei.toString(10),
    estimated_gas_wei: estimatedGasWei.toString(10),
    gas_safety_margin_wei: gasSafetyMarginWei.toString(10),
    total_required_sepolia_wei: totalRequiredSepoliaWei.toString(10),
    transaction_submitted: true,
  };
}

async function main() {
  const res = await runFundingWorkflow(process.env);
  if (!res.ok) {
    process.stderr.write(JSON.stringify(res));
    process.exit(res.exitCode);
  }
  process.stdout.write(JSON.stringify(res));
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1]);
if (isMain) {
  main().catch((err) => {
    const safeMsg = sanitizeBridgeError(err?.message || "Funding bridge error", [
      process.env.IRYS_SIGNER_PRIVATE_KEY,
      process.env.IRYS_RPC_URL,
    ]);
    process.stderr.write(JSON.stringify({ ok: false, status: "FUNDING_FAILED", error: safeMsg, transaction_submitted: false }));
    process.exit(1);
  });
}
