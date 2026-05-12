import { resolve } from "node:path";
import process from "node:process";

function isMissingFileError(error: unknown): boolean {
  return typeof error === "object" && error !== null && "code" in error && error.code === "ENOENT";
}

function loadLocalEnv(): void {
  try {
    process.loadEnvFile(resolve(process.cwd(), ".env"));
  } catch (error) {
    if (!isMissingFileError(error)) {
      throw error;
    }
  }
}

function envValue(name: string, fallback: string): string {
  const value = process.env[name]?.trim();
  return value === undefined || value.length === 0 ? fallback : value;
}

function envPort(name: string, fallback: number): number {
  const value = process.env[name]?.trim();
  if (value === undefined || value.length === 0) {
    return fallback;
  }

  const port = Number.parseInt(value, 10);
  if (!Number.isInteger(port) || port < 1 || port > 65_535 || String(port) !== value) {
    throw new Error(`${name} must be an integer TCP port from 1 to 65535.`);
  }

  return port;
}

function envList(name: string): string[] {
  return (process.env[name] ?? "")
    .split(",")
    .map((value) => value.trim())
    .filter((value) => value.length > 0);
}

loadLocalEnv();

process.env.NODE_ENV ??= "development";
process.env.LOCAL_DEV ??= "true";

const apiHost = envValue("SKILLLAYER_API_HOST", "127.0.0.1");
const apiPort = envPort("SKILLLAYER_API_PORT", 4173);
const webHost = envValue("SKILLLAYER_WEB_HOST", "127.0.0.1");
const webPort = envPort("SKILLLAYER_WEB_PORT", 5173);
const webOrigin = `http://${webHost}:${webPort}`;
const allowedOrigins = Array.from(new Set([webOrigin, `http://localhost:${webPort}`, ...envList("SKILLLAYER_ALLOWED_ORIGINS")]));
const storeRoot = resolve(process.cwd(), envValue("SKILLLAYER_STORE_ROOT", "tmp/impact-review-app"));
const githubWebhookSecret = envValue("SKILLLAYER_GITHUB_WEBHOOK_SECRET", "local-dev-synthetic-webhook-secret");

const { buildServer } = await import("./server.js");
const app = await buildServer({ storeRoot, resetOnStart: true, allowedOrigins, githubWebhookSecret });

await app.listen({ host: apiHost, port: apiPort });
console.log(`Impact Review API listening on http://${apiHost}:${apiPort}`);
