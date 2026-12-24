import path from "node:path";
import { fileURLToPath } from "node:url";
import { Uploader } from "@irys/upload";
import { Ethereum } from "@irys/upload-ethereum";

const DEFAULT_MAX_BYTES = 1024 * 1024;
const MAX_TAGS = 20;
const SAFE_TAG_NAME_RE = /^[A-Za-z0-9._-]+$/;
const ETH_PRIVKEY_RE = /^(0x)?([0-9a-fA-F]{64})$/;
const SECP256K1_N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const IDEMPOTENCY_KEY_RE = /^[A-Za-z0-9:_-]{8,128}$/;
const FORBIDDEN_TAG_NAMES = new Set([
  "private-key",
  "private_key",
  "authorization",
  "rpc-url",
  "rpc_url",
  "secret",
  "password",
  "token",
]);

export function sanitizeBridgeError(message, secrets = []) {
  let cleaned = String(message || "Unknown Irys bridge error");
  for (const s of secrets) {
    if (s && String(s).trim()) {
      cleaned = cleaned.split(String(s).trim()).join("[REDACTED]");
    }
  }
  cleaned = cleaned.replace(/0x[a-fA-F0-9]{64}/g, "[REDACTED_HEX_KEY]");
  return cleaned.slice(0, 300);
}

export function validateBridgeInput({
  privateKey,
  rpcUrl,
  network = "devnet",
  token = "ethereum",
  allowMainnet = false,
  payloadLength,
  maxBytes = DEFAULT_MAX_BYTES,
  tagsJson = "[]",
  idempotencyKey = null,
}) {
  const cleanNet = String(network || "devnet").trim().toLowerCase();
  const cleanToken = String(token || "ethereum").trim().toLowerCase();

  if (cleanNet !== "devnet" && cleanNet !== "mainnet") {
    return { ok: false, exitCode: 1, errorCode: "invalid_network", message: `Unsupported IRYS_NETWORK: ${cleanNet}` };
  }
  if (cleanNet === "mainnet" && !allowMainnet) {
    return { ok: false, exitCode: 1, errorCode: "mainnet_blocked", message: "Mainnet blocked unless IRYS_ALLOW_MAINNET=true" };
  }
  if (cleanToken !== "ethereum") {
    return { ok: false, exitCode: 1, errorCode: "invalid_token", message: `Unsupported IRYS_TOKEN: ${cleanToken}` };
  }
  if (!privateKey || !String(privateKey).trim()) {
    return { ok: false, exitCode: 2, errorCode: "missing_config", message: "Missing IRYS_SIGNER_PRIVATE_KEY" };
  }
  const keyMatch = ETH_PRIVKEY_RE.exec(String(privateKey).trim());
  if (!keyMatch || BigInt("0x" + keyMatch[2]) < 1n || BigInt("0x" + keyMatch[2]) >= SECP256K1_N) {
    return { ok: false, exitCode: 1, errorCode: "invalid_wallet", message: "IRYS_SIGNER_PRIVATE_KEY format or secp256k1 scalar is invalid" };
  }
  if (idempotencyKey !== null && idempotencyKey !== undefined) {
    const cleanIdem = String(idempotencyKey).trim();
    if (!IDEMPOTENCY_KEY_RE.test(cleanIdem)) {
      return { ok: false, exitCode: 1, errorCode: "invalid_idempotency_key", message: "IRYS_IDEMPOTENCY_KEY must be 8-128 safe characters" };
    }
  }
  let parsedRpc;
  try {
    parsedRpc = new URL(String(rpcUrl || "").trim());
  } catch {
    return { ok: false, exitCode: 2, errorCode: "missing_config", message: "Invalid or missing IRYS_RPC_URL" };
  }
  if (parsedRpc.protocol !== "https:" || !parsedRpc.hostname) {
    return { ok: false, exitCode: 1, errorCode: "invalid_rpc", message: "IRYS_RPC_URL must be a valid https:// URL" };
  }
  if (parsedRpc.username || parsedRpc.password) {
    return { ok: false, exitCode: 1, errorCode: "invalid_rpc", message: "IRYS_RPC_URL must not contain embedded credentials" };
  }
  const rpcHost = parsedRpc.hostname.toLowerCase();
  if (rpcHost === "localhost" || rpcHost.endsWith(".localhost") || rpcHost.endsWith(".local") || rpcHost.endsWith(".internal")) {
    return { ok: false, exitCode: 1, errorCode: "invalid_rpc", message: "IRYS_RPC_URL cannot target localhost or internal hostnames" };
  }
  if (!Number.isInteger(payloadLength) || payloadLength <= 0) {
    return { ok: false, exitCode: 1, errorCode: "invalid_input", message: "Payload must be non-empty" };
  }
  if (payloadLength > maxBytes) {
    return { ok: false, exitCode: 1, errorCode: "payload_too_large", message: `Payload ${payloadLength} exceeds max ${maxBytes} bytes` };
  }
  let tags;
  try {
    tags = JSON.parse(tagsJson);
  } catch {
    return { ok: false, exitCode: 1, errorCode: "invalid_tags", message: "IRYS_TAGS_JSON must be valid JSON" };
  }
  if (!Array.isArray(tags) || tags.length > MAX_TAGS) {
    return { ok: false, exitCode: 1, errorCode: "invalid_tags", message: `Tags must be an array of at most ${MAX_TAGS} items` };
  }
  for (const tag of tags) {
    if (
      !tag ||
      typeof tag.name !== "string" ||
      typeof tag.value !== "string" ||
      !tag.name.trim() ||
      tag.name.length > 256 ||
      tag.value.length > 1024 ||
      !SAFE_TAG_NAME_RE.test(tag.name) ||
      FORBIDDEN_TAG_NAMES.has(tag.name.toLowerCase())
    ) {
      return { ok: false, exitCode: 1, errorCode: "invalid_tags", message: "Each tag must have a safe name and bounded string value" };
    }
  }
  return { ok: true, network: cleanNet, token: cleanToken, rpcUrl: parsedRpc.toString(), tags };
}

export async function readBoundedStream(stream, maxBytes = DEFAULT_MAX_BYTES) {
  const chunks = [];
  let total = 0;
  for await (const chunk of stream) {
    const buf = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    total += buf.length;
    if (total > maxBytes) {
      if (typeof stream.destroy === "function") {
        stream.destroy();
      }
      const err = new Error(`Payload exceeded max ${maxBytes} bytes`);
      err.code = "payload_too_large";
      throw err;
    }
    chunks.push(buf);
  }
  return Buffer.concat(chunks);
}

async function main() {
  const privateKey = process.env.IRYS_SIGNER_PRIVATE_KEY;
  const rpcUrl = process.env.IRYS_RPC_URL;
  const network = process.env.IRYS_NETWORK || "devnet";
  const token = process.env.IRYS_TOKEN || "ethereum";
  const allowMainnet = process.env.IRYS_ALLOW_MAINNET === "true";
  const maxBytes = Number.parseInt(process.env.IRYS_UPLOAD_MAX_BYTES || String(DEFAULT_MAX_BYTES), 10) || DEFAULT_MAX_BYTES;
  const tagsJson = process.env.IRYS_TAGS_JSON || "[]";
  const idempotencyKey = process.env.IRYS_IDEMPOTENCY_KEY || null;

  let payload;
  try {
    payload = await readBoundedStream(process.stdin, maxBytes);
  } catch (err) {
    process.stderr.write(JSON.stringify({ error_code: err?.code || "invalid_input", message: err?.message || "Invalid stdin" }));
    process.exit(1);
  }
  const check = validateBridgeInput({
    privateKey,
    rpcUrl,
    network,
    token,
    allowMainnet,
    payloadLength: payload.length,
    maxBytes,
    tagsJson,
    idempotencyKey,
  });
  if (!check.ok) {
    process.stderr.write(JSON.stringify({ error_code: check.errorCode, message: check.message }));
    process.exit(check.exitCode);
  }

  let builder = Uploader(Ethereum).withWallet(privateKey.trim()).withRpc(check.rpcUrl);
  builder = check.network === "mainnet" ? builder.mainnet() : builder.devnet();

  const irys = await builder;
  const receipt = await irys.upload(payload, { tags: check.tags });
  if (!receipt || !receipt.id) {
    process.stderr.write(JSON.stringify({ error_code: "invalid_receipt", message: "Missing transaction id in SDK receipt" }));
    process.exit(1);
  }

  const output = {
    id: receipt.id,
    network: check.network,
    token: check.token,
    address: irys.address ?? null,
    timestamp: receipt.timestamp ?? null,
    bytes_uploaded: payload.length,
    idempotency_key: idempotencyKey,
    sdk_idempotency_enforced: false,
  };
  process.stdout.write(JSON.stringify(output));
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1]);
if (isMain) {
  main().catch((err) => {
    const rawMsg = err?.message || "Irys upload bridge failed";
    const safeMsg = sanitizeBridgeError(rawMsg, [process.env.IRYS_SIGNER_PRIVATE_KEY, process.env.IRYS_RPC_URL]);
    const code = /insufficient|balance/i.test(safeMsg)
      ? "insufficient_balance"
      : /rpc|network|fetch/i.test(safeMsg)
        ? "rpc_failure"
        : "upload_rejected";
    process.stderr.write(JSON.stringify({ error_code: code, message: safeMsg }));
    process.exit(1);
  });
}
