import { describe, expect, it } from "vitest";
import { RuntimeConfigurationError } from "@/lib/domain/errors";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";

const encryptionKey = Buffer.alloc(32, 3).toString("base64");

describe("operational runtime config", () => {
  it("requires database, workspace, auth service, and encryption settings", () => {
    expect(() => loadOperationalRuntimeConfig({})).toThrow(RuntimeConfigurationError);
  });

  it("parses explicit Slack sync tuning values", () => {
    const config = loadOperationalRuntimeConfig({
      CONNECTOR_AUTH_SERVICE_URL: "https://auth.tracesearch.tech",
      DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
      SLACK_SYNC_PAGE_SIZE: "25",
      SLACK_SYNC_RETRY_COUNT: "2",
      TOKEN_ENCRYPTION_KEY_BASE64: encryptionKey,
    });

    expect(config).toMatchObject({
      authServiceUrl: "https://auth.tracesearch.tech",
      slackPageSize: 25,
      slackRetryCount: 2,
      workspaceId: "ws_pilot_1",
    });
  });

  it("rejects encryption keys that do not decode to 32 bytes", () => {
    expect(() =>
      loadOperationalRuntimeConfig({
        CONNECTOR_AUTH_SERVICE_URL: "https://auth.tracesearch.tech",
        DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
        SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
        SLACK_SYNC_PAGE_SIZE: "25",
        SLACK_SYNC_RETRY_COUNT: "2",
        TOKEN_ENCRYPTION_KEY_BASE64: Buffer.alloc(8, 1).toString("base64"),
      }),
    ).toThrow(RuntimeConfigurationError);
  });

  it("does not require Slack OAuth credential environment variables", () => {
    const config = loadOperationalRuntimeConfig({
      CONNECTOR_AUTH_SERVICE_URL: "https://auth.tracesearch.tech",
      DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
      SLACK_CLIENT_ID: "",
      SLACK_CLIENT_SECRET: "",
      SLACK_REDIRECT_URI: "",
      SLACK_SYNC_PAGE_SIZE: "25",
      SLACK_SYNC_RETRY_COUNT: "2",
      TOKEN_ENCRYPTION_KEY_BASE64: encryptionKey,
    });

    expect(config.authServiceUrl).toBe("https://auth.tracesearch.tech");
  });
});
