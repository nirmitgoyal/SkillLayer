import react from "@vitejs/plugin-react";
import { resolve } from "node:path";
import { defineConfig, loadEnv } from "vite";

const repoRoot = resolve(__dirname, "../..");

function envValue(env: Record<string, string>, name: string, fallback: string): string {
  const value = env[name]?.trim();
  return value === undefined || value.length === 0 ? fallback : value;
}

function envPort(env: Record<string, string>, name: string, fallback: number): number {
  const value = env[name]?.trim();
  if (value === undefined || value.length === 0) {
    return fallback;
  }

  const port = Number.parseInt(value, 10);
  if (!Number.isInteger(port) || port < 1 || port > 65_535 || String(port) !== value) {
    throw new Error(`${name} must be an integer TCP port from 1 to 65535.`);
  }

  return port;
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, repoRoot, "");
  const host = envValue(env, "SKILLLAYER_WEB_HOST", "127.0.0.1");
  const port = envPort(env, "SKILLLAYER_WEB_PORT", 5173);

  return {
    envDir: repoRoot,
    plugins: [react()],
    root: resolve(__dirname),
    build: {
      outDir: "../../dist/web",
      emptyOutDir: true
    },
    server: {
      host,
      port,
      strictPort: true
    },
    resolve: {
      alias: {
        "@skilllayer/contracts": resolve(__dirname, "../../packages/contracts/src")
      }
    }
  };
});
