import fs from "node:fs";
import path from "node:path";
import dns from "node:dns/promises";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../..");

export function parseEnvFile(text) {
  const env = {};
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq <= 0) continue;
    const key = line.slice(0, eq).trim();
    let val = line.slice(eq + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    env[key] = val;
  }
  return env;
}

export function loadDotEnv(repoRoot = REPO_ROOT) {
  const envPath = path.join(repoRoot, ".env");
  if (!fs.existsSync(envPath)) return {};
  return parseEnvFile(fs.readFileSync(envPath, "utf8"));
}

export function loadDdnsConfig(repoRoot = REPO_ROOT) {
  const cfgPath = path.join(repoRoot, "config", "ddns.json");
  if (!fs.existsSync(cfgPath)) {
    throw new Error(
      "config/ddns.json not found. Copy config/ddns.example.json to config/ddns.json first."
    );
  }
  const parsed = JSON.parse(fs.readFileSync(cfgPath, "utf8"));
  if (!Array.isArray(parsed.domains)) {
    throw new Error("config/ddns.json must contain a 'domains' array.");
  }
  return parsed.domains;
}

export function shouldUpdateEntry(entry) {
  return entry?.updater === "sdk";
}

async function getPublicIpv4() {
  const res = await fetch("https://api.ipify.org?format=json");
  if (!res.ok) throw new Error(`ipify failed: HTTP ${res.status}`);
  const data = await res.json();
  return data.ip;
}

async function resolveIpv4(domain) {
  try {
    const addrs = await dns.resolve4(domain);
    return addrs[0] ?? null;
  } catch {
    return null;
  }
}

async function cmdStatus(domains) {
  const publicIp = await getPublicIpv4();
  console.log(`Current public IPv4: ${publicIp}`);
  for (const entry of domains) {
    const resolved = await resolveIpv4(entry.name);
    const match = resolved === publicIp ? "MATCH" : "DIFF/NONE";
    console.log(
      `- ${entry.name} [${entry.provider}, updater=${entry.updater}] -> ${resolved ?? "unresolved"} (${match})`
    );
  }
}

async function updateDuckDns(entry, env) {
  const token = process.env[entry.token_env] || env[entry.token_env];
  if (!token) {
    throw new Error(`Missing env ${entry.token_env} for ${entry.name}`);
  }
  const sub = entry.subdomain || entry.name.replace(/\.duckdns\.org$/i, "");
  const url = `https://www.duckdns.org/update?domains=${encodeURIComponent(sub)}&token=${encodeURIComponent(token)}&ip=`;
  const res = await fetch(url);
  const body = (await res.text()).trim();
  if (!res.ok || body !== "OK") {
    throw new Error(`DuckDNS update failed for ${entry.name}: ${res.status} ${body}`);
  }
  return body;
}

async function updateFreeDns(entry, env) {
  const updateUrl = process.env[entry.update_url_env] || env[entry.update_url_env];
  if (!updateUrl) {
    throw new Error(`Missing env ${entry.update_url_env} for ${entry.name}`);
  }
  const res = await fetch(updateUrl);
  const body = (await res.text()).trim();
  if (!res.ok) {
    throw new Error(`FreeDNS update failed for ${entry.name}: ${res.status} ${body}`);
  }
  return body;
}

async function cmdUpdate(domains, env) {
  for (const entry of domains) {
    if (!shouldUpdateEntry(entry)) {
      console.log(`- ${entry.name}: skipped (updater=${entry.updater})`);
      continue;
    }
    if (entry.provider === "duckdns") {
      const result = await updateDuckDns(entry, env);
      console.log(`- ${entry.name}: updated (${result})`);
    } else if (entry.provider === "freedns") {
      const result = await updateFreeDns(entry, env);
      console.log(`- ${entry.name}: updated (${result})`);
    } else {
      console.log(`- ${entry.name}: unsupported sdk provider '${entry.provider}'`);
    }
  }
}

async function main() {
  const cmd = process.argv[2] || "status";
  const domains = loadDdnsConfig();
  const env = loadDotEnv();

  if (cmd === "status") {
    await cmdStatus(domains);
  } else if (cmd === "update") {
    await cmdUpdate(domains, env);
  } else {
    console.error("Usage: node tools/ddns/manage-ddns.mjs [status|update]");
    process.exitCode = 1;
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((err) => {
    console.error(err.message);
    process.exitCode = 1;
  });
}
