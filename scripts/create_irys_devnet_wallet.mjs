/**
 * Explicit user-invoked Devnet-only Ethereum wallet generator for ProofStack AI.
 * Dedicated Ethereum Sepolia-funded Irys Devnet wallet (never Mainnet).
 * NEVER invoked automatically on startup. NEVER prints private keys or mnemonics.
 *
 * Usage:
 *   node scripts/create_irys_devnet_wallet.mjs --check
 *   node scripts/create_irys_devnet_wallet.mjs --write-env [--force]
 */
import crypto from "node:crypto";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const repoRoot = path.resolve(__dirname, "..");
const defaultEnvPath = path.join(repoRoot, "backend", ".env");

// secp256k1 curve order N
const SECP256K1_N = 0xfffffffffffffffffffffffffffffffebaaedce6af48a03bbfd25e8cd0364141n;
const HEX_64_RE = /^(0x)?([0-9a-fA-F]{64})$/;

const require = createRequire(path.join(repoRoot, "backend", "irys_bridge", "package.json"));
const { Wallet } = require("@ethersproject/wallet");

export function isValidSecp256k1Key(rawKey) {
  if (typeof rawKey !== "string") return false;
  const trimmed = rawKey.trim();
  const match = HEX_64_RE.exec(trimmed);
  if (!match) return false;
  const scalar = BigInt("0x" + match[2]);
  return scalar >= 1n && scalar < SECP256K1_N;
}

export function deriveEthereumAddress(rawKey) {
  if (!isValidSecp256k1Key(rawKey)) {
    throw new Error("Invalid secp256k1 private key scalar.");
  }
  const match = HEX_64_RE.exec(rawKey.trim());
  const normalized = "0x" + match[2].toLowerCase();
  return new Wallet(normalized).address;
}

export function generateValidSecp256k1Key() {
  for (let i = 0; i < 16; i += 1) {
    const bytes = crypto.randomBytes(32);
    const candidate = "0x" + bytes.toString("hex");
    if (isValidSecp256k1Key(candidate)) {
      return candidate;
    }
  }
  throw new Error("Failed to generate valid secp256k1 scalar.");
}

export function inspectEnvWallet(envContent) {
  const lines = envContent ? String(envContent).split(/\r?\n/) : [];
  const keyLines = [];
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const match = /^IRYS_SIGNER_PRIVATE_KEY\s*=\s*(.*)$/.exec(trimmed);
    if (match) {
      keyLines.push(match[1].trim().replace(/^["']|["']$/g, ""));
    }
  }

  if (keyLines.length > 1) {
    return {
      status: "DUPLICATE_WALLET_KEYS",
      wallet_configured: false,
      address: null,
      duplicate_count: keyLines.length,
      private_key_printed: false,
    };
  }
  if (keyLines.length === 0 || !keyLines[0]) {
    return {
      status: "BLOCKED_WALLET_NOT_CONFIGURED",
      wallet_configured: false,
      address: null,
      duplicate_count: 0,
      private_key_printed: false,
    };
  }
  const raw = keyLines[0];
  if (!isValidSecp256k1Key(raw)) {
    return {
      status: "INVALID_WALLET",
      wallet_configured: false,
      address: null,
      duplicate_count: 0,
      private_key_printed: false,
    };
  }
  return {
    status: "CONFIGURED",
    wallet_configured: true,
    address: deriveEthereumAddress(raw),
    duplicate_count: 0,
    private_key_printed: false,
  };
}

export function writeDevnetWalletToEnv(envPath, { force = false, fsModule = fs } = {}) {
  const envExists = fsModule.existsSync(envPath);
  const existingContent = envExists ? fsModule.readFileSync(envPath, "utf8") : "";
  const current = inspectEnvWallet(existingContent);

  if ((current.status !== "BLOCKED_WALLET_NOT_CONFIGURED") && !force) {
    return {
      ok: false,
      exitCode: 2,
      result: {
        status: "BLOCKED",
        existing_status: current.status,
        message:
          "Existing or duplicate IRYS_SIGNER_PRIVATE_KEY detected in backend/.env. Pass --force to back up and replace.",
        private_key_printed: false,
      },
    };
  }

  let backupFile = null;
  if (envExists && force && current.status !== "BLOCKED_WALLET_NOT_CONFIGURED") {
    backupFile = `${envPath}.bak.${Date.now()}`;
    fsModule.copyFileSync(envPath, backupFile);
    if (!fsModule.existsSync(backupFile)) {
      throw new Error("Backup verification failed before wallet replacement.");
    }
    const origSize = fsModule.statSync(envPath).size;
    const bakSize = fsModule.statSync(backupFile).size;
    if (bakSize !== origSize) {
      throw new Error("Backup size mismatch before wallet replacement.");
    }
  }

  const privateKey = generateValidSecp256k1Key();
  const address = deriveEthereumAddress(privateKey);

  const lines = existingContent ? existingContent.split(/\r?\n/) : [];
  const filtered = lines.filter((l) => !/^\s*IRYS_SIGNER_PRIVATE_KEY\s*=/.test(l));
  while (filtered.length > 0 && filtered[filtered.length - 1] === "") {
    filtered.pop();
  }
  filtered.push(`IRYS_SIGNER_PRIVATE_KEY=${privateKey}`);
  const nextContent = filtered.join("\n") + "\n";

  const dir = path.dirname(envPath);
  fsModule.mkdirSync(dir, { recursive: true });
  const tmpPath = `${envPath}.tmp.${process.pid}.${crypto.randomBytes(4).toString("hex")}`;
  try {
    fsModule.writeFileSync(tmpPath, nextContent, { encoding: "utf8", mode: 0o600 });
    const verified = inspectEnvWallet(fsModule.readFileSync(tmpPath, "utf8"));
    if (verified.status !== "CONFIGURED" || verified.address !== address) {
      throw new Error("Post-write wallet verification failed.");
    }
    fsModule.renameSync(tmpPath, envPath);
    try {
      fsModule.chmodSync(envPath, 0o600);
    } catch {
      // Windows NTFS permissions rely on user-profile ACLs.
    }
  } catch (err) {
    try {
      if (fsModule.existsSync(tmpPath)) fsModule.unlinkSync(tmpPath);
    } catch {
      // ignore cleanup error
    }
    throw err;
  }

  return {
    ok: true,
    exitCode: 0,
    result: {
      status: "CREATED",
      wallet_purpose: "Dedicated Ethereum Sepolia-funded Irys Devnet wallet (never Mainnet)",
      address,
      env_file: path.basename(path.dirname(envPath)) + "/" + path.basename(envPath),
      backup_created: Boolean(backupFile),
      network_policy: "devnet_only",
      private_key_printed: false,
    },
  };
}

const isMain = process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1]);
if (isMain) {
  const args = new Set(process.argv.slice(2));
  const isCheck = args.has("--check");
  const isWrite = args.has("--write-env");
  const isForce = args.has("--force");

  if (!isCheck && !isWrite) {
    console.error(JSON.stringify({ status: "ERROR", message: "Specify --check or --write-env" }));
    process.exit(1);
  }

  const envExists = fs.existsSync(defaultEnvPath);
  const content = envExists ? fs.readFileSync(defaultEnvPath, "utf8") : "";

  if (isCheck) {
    const info = inspectEnvWallet(content);
    console.log(
      JSON.stringify({
        ...info,
        env_file_exists: envExists,
        wallet_purpose: "Dedicated Ethereum Sepolia-funded Irys Devnet wallet (never Mainnet)",
      }),
    );
    process.exit(info.wallet_configured ? 0 : (info.status === "BLOCKED_WALLET_NOT_CONFIGURED" ? 2 : 1));
  }

  const outcome = writeDevnetWalletToEnv(defaultEnvPath, { force: isForce });
  if (!outcome.ok) {
    console.error(JSON.stringify(outcome.result));
    process.exit(outcome.exitCode);
  }
  console.log(JSON.stringify(outcome.result));
}
