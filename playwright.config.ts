import { resolve } from "node:path";
import process from "node:process";

import { defineConfig, devices } from "@playwright/test";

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

loadLocalEnv();

const apiHost = envValue("SKILLLAYER_API_HOST", "127.0.0.1");
const apiPort = envPort("SKILLLAYER_API_PORT", 4173);
const webHost = envValue("SKILLLAYER_WEB_HOST", "127.0.0.1");
const webPort = envPort("SKILLLAYER_WEB_PORT", 5173);
const apiBaseURL = envValue("VITE_API_BASE_URL", `http://${apiHost}:${apiPort}`);
const webBaseURL = `http://${webHost}:${webPort}`;
const inheritedEnv = `SKILLLAYER_API_HOST=${apiHost} SKILLLAYER_API_PORT=${apiPort} SKILLLAYER_WEB_HOST=${webHost} SKILLLAYER_WEB_PORT=${webPort} VITE_API_BASE_URL=${apiBaseURL}`;

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 30_000,
  workers: 1,
  use: {
    baseURL: webBaseURL,
    trace: "retain-on-failure"
  },
  webServer: [
    {
      command: `cross-env NODE_ENV=test LOCAL_DEV=true ${inheritedEnv} npm run dev:api`,
      url: `${apiBaseURL}/healthz`,
      reuseExistingServer: true
    },
    {
      command: `cross-env ${inheritedEnv} npm run dev:web`,
      url: webBaseURL,
      reuseExistingServer: true
    }
  ],
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 1000 } }
    },
    {
      name: "tablet",
      use: { ...devices["iPad Mini"], browserName: "chromium" }
    },
    {
      name: "mobile",
      use: { ...devices["iPhone 13"], browserName: "chromium" }
    }
  ]
});
