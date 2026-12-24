import path from "node:path";
import { fileURLToPath } from "node:url";
import { Uploader } from "@irys/upload";
import { Ethereum } from "@irys/upload-ethereum";
import { sanitizeBridgeError } from "./upload.mjs";

const ETH_PRIVKEY_RE = /^(0x)?([0-9a-fA-F]{64})$/;
const SECP256K1_N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const MAX_BUNDLER_RESPONSE_BYTES = 65536;
const PRICE_TIMEOUT_MS = 10000;
const INTEGER_STR_RE = /^[0-9]+$/;

export function validateAssessmentInput({
  network = "devnet",
  token = "ethereum",
  allowMainnet = false,
  payloadBytes = 1024,
  privateKey = "",
  rpcUrl = "",
}) {
  const cleanNet = String(network || "devnet").trim().toLowerCase();
  const cleanToken = String(token || "ethereum").trim().toLowerCase();
  if (cleanNet !== "devnet" && cleanNet !== "mainnet") {
    return { ok: false, exitCode: 1, errorCode: "invalid_network", message: `Unsupported IRYS_NETWORK: ${cleanNet}` };
  }
  if (cleanNet === "mainnet" && !allowMainnet) {
    return { ok: false, exitCode: 2, errorCode: "mainnet_blocked", message: "Mainnet blocked unless IRYS_ALLOW_MAINNET=true" };
  }
  if (cleanToken !== "ethereum") {
    return { ok: false, exitCode: 1, errorCode: "invalid_token", message: `Unsupported IRYS_TOKEN: ${cleanToken}` };
  }
  const bytesInt = Number.parseInt(String(payloadBytes), 10);
  if (!Number.isInteger(bytesInt) || bytesInt <= 0 || bytesInt > 10 * 1024 * 1024) {
    return { ok: false, exitCode: 1, errorCode: "invalid_input", message: "IRYS_PAYLOAD_BYTES must be between 1 and 10485760" };
  }
  const hasWallet = Boolean(privateKey && String(privateKey).trim());
  if (hasWallet) {
    const m = ETH_PRIVKEY_RE.exec(String(privateKey).trim());
    if (!m || BigInt("0x" + m[2]) < 1n || BigInt("0x" + m[2]) >= SECP256K1_N) {
      return { ok: false, exitCode: 1, errorCode: "invalid_wallet", message: "IRYS_SIGNER_PRIVATE_KEY format or scalar is invalid" };
    }
  }
  const hasRpc = Boolean(rpcUrl && String(rpcUrl).trim());
  if (hasRpc) {
    try {
      const u = new URL(String(rpcUrl).trim());
      const host = u.hostname.toLowerCase();
      if (
        u.protocol !== "https:" ||
        u.username ||
        u.password ||
        host === "localhost" ||
        host.endsWith(".localhost") ||
        host.endsWith(".local") ||
        host.endsWith(".internal")
      ) {
        return { ok: false, exitCode: 1, errorCode: "invalid_rpc", message: "IRYS_RPC_URL must be a public https:// URL without credentials" };
      }
    } catch {
      return { ok: false, exitCode: 1, errorCode: "invalid_rpc", message: "IRYS_RPC_URL is invalid" };
    }
  }
  return { ok: true, network: cleanNet, token: cleanToken, payloadBytes: bytesInt, hasWallet, hasRpc };
}

async function readBoundedText(response, maxBytes = MAX_BUNDLER_RESPONSE_BYTES) {
  const cl = response.headers?.get?.("content-length");
  if (cl && /^\d+$/.test(cl) && Number.parseInt(cl, 10) > maxBytes) {
    throw new Error("Bundler response exceeded maximum allowed size.");
  }
  const text = await response.text();
  if (Buffer.byteLength(text, "utf8") > maxBytes) {
    throw new Error("Bundler response exceeded maximum allowed size.");
  }
  return text.trim();
}

export async function runAssessment(
  envInput,
  { fetchFn = fetch, sdkFactory = null } = {},
) {
  const privateKey = envInput.IRYS_SIGNER_PRIVATE_KEY || "";
  const rpcUrl = envInput.IRYS_RPC_URL || "";
  const network = envInput.IRYS_NETWORK || "devnet";
  const token = envInput.IRYS_TOKEN || "ethereum";
  const allowMainnet = envInput.IRYS_ALLOW_MAINNET === "true";
  const payloadBytes = envInput.IRYS_PAYLOAD_BYTES || "1024";

  const check = validateAssessmentInput({
    network,
    token,
    allowMainnet,
    payloadBytes,
    privateKey,
    rpcUrl,
  });
  if (!check.ok) {
    return { ok: false, exitCode: check.exitCode, error: { error_code: check.errorCode, message: check.message } };
  }

  const bundlerBase = check.network === "mainnet" ? "https://uploader.irys.xyz" : "https://devnet.irys.xyz";
  if (!check.hasWallet || !check.hasRpc) {
    const priceRes = await fetchFn(`${bundlerBase}/price/${check.token}/${check.payloadBytes}`, {
      redirect: "error",
      signal: AbortSignal.timeout(PRICE_TIMEOUT_MS),
    });
    if (priceRes.status >= 300 && priceRes.status < 400) {
      return { ok: false, exitCode: 1, error: { error_code: "redirect_rejected", message: `HTTP ${priceRes.status} redirect rejected` } };
    }
    if (!priceRes.ok) {
      return { ok: false, exitCode: 1, error: { error_code: "price_check_failed", message: `HTTP ${priceRes.status}` } };
    }
    const priceAtomic = await readBoundedText(priceRes);
    if (!INTEGER_STR_RE.test(priceAtomic)) {
      return { ok: false, exitCode: 1, error: { error_code: "malformed_bundler_response", message: "Bundler price response was not an integer" } };
    }
    return {
      ok: true,
      exitCode: 0,
      data: {
        network: check.network,
        token: check.token,
        bundler_url: bundlerBase,
        payload_bytes: check.payloadBytes,
        price_atomic: priceAtomic,
        balance_atomic: null,
        sufficient: false,
        funding_required_atomic: null,
        funding_status: check.hasWallet ? "FUNDING_STATUS_UNKNOWN" : "BLOCKED_WALLET_NOT_CONFIGURED",
        wallet_configured: check.hasWallet,
        transaction_submitted: false,
      },
    };
  }

  if (check.hasRpc) {
    // Verify Sepolia chain ID via read-only eth_chainId
    const chainRes = await fetchFn(rpcUrl.trim(), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", method: "eth_chainId", params: [], id: 1 }),
      redirect: "error",
      signal: AbortSignal.timeout(PRICE_TIMEOUT_MS),
    });
    if (!chainRes.ok) {
      return { ok: false, exitCode: 1, error: { error_code: "rpc_unavailable", message: `RPC HTTP ${chainRes.status}` } };
    }
    const chainBody = JSON.parse(await readBoundedText(chainRes));
    if (String(chainBody?.result || "").toLowerCase() !== "0xaa36a7") {
      return {
        ok: false,
        exitCode: 1,
        error: { error_code: "wrong_chain_id", message: `Expected Sepolia 0xaa36a7, got ${chainBody?.result}` },
      };
    }
  }

  const irys = sdkFactory
    ? await sdkFactory({ privateKey: privateKey.trim(), rpcUrl: rpcUrl.trim(), network: check.network })
    : await (check.network === "mainnet"
        ? Uploader(Ethereum).withWallet(privateKey.trim()).withRpc(rpcUrl.trim()).mainnet()
        : Uploader(Ethereum).withWallet(privateKey.trim()).withRpc(rpcUrl.trim()).devnet());

  let sepoliaBalanceWei = null;
  if (check.hasRpc && irys.address) {
    try {
      const balRes = await fetchFn(rpcUrl.trim(), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ jsonrpc: "2.0", method: "eth_getBalance", params: [irys.address, "latest"], id: 2 }),
        redirect: "error",
        signal: AbortSignal.timeout(PRICE_TIMEOUT_MS),
      });
      if (balRes.ok) {
        const balBody = JSON.parse(await readBoundedText(balRes));
        if (typeof balBody?.result === "string" && balBody.result.startsWith("0x")) {
          sepoliaBalanceWei = BigInt(balBody.result).toString(10);
        }
      }
    } catch {
      sepoliaBalanceWei = null;
    }
  }

  const [priceBn, balanceBn] = await Promise.all([
    irys.getPrice(check.payloadBytes),
    irys.getBalance(),
  ]);
  const sufficient = balanceBn.gte(priceBn);
  const shortfall = sufficient ? "0" : priceBn.minus(balanceBn).toFixed(0);

  return {
    ok: true,
    exitCode: 0,
    data: {
      network: check.network,
      token: check.token,
      bundler_url: bundlerBase,
      address: irys.address ?? null,
      sepolia_balance_wei: sepoliaBalanceWei,
      payload_bytes: check.payloadBytes,
      price_atomic: priceBn.toFixed(0),
      balance_atomic: balanceBn.toFixed(0),
      sufficient,
      funding_required_atomic: shortfall,
      funding_status: sufficient ? "FUNDED" : "INSUFFICIENT_IRYS_BALANCE",
      wallet_configured: true,
      transaction_submitted: false,
    },
  };
}

async function main() {
  const res = await runAssessment(process.env);
  if (!res.ok) {
    process.stderr.write(JSON.stringify(res.error));
    process.exit(res.exitCode);
  }
  process.stdout.write(JSON.stringify(res.data));
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1]);
if (isMain) {
  main().catch((err) => {
    const safeMsg = sanitizeBridgeError(err?.message || "Assessment failed", [
      process.env.IRYS_SIGNER_PRIVATE_KEY,
      process.env.IRYS_RPC_URL,
    ]);
    process.stderr.write(JSON.stringify({ error_code: "assessment_failed", message: safeMsg }));
    process.exit(1);
  });
}
