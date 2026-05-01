import { describe, expect, it } from "vitest";
import { RuntimeConfigurationError } from "@/lib/domain/errors";
import {
  loadConnectorAuthRuntimeConfig,
  loadOperationalRuntimeConfig,
} from "@/lib/runtime/config";

const encryptionKey = Buffer.alloc(32, 3).toString("base64");

describe("operational runtime config", () => {
  it("requires database, workspace, and encryption settings", () => {
    expect(() => loadOperationalRuntimeConfig({})).toThrow(RuntimeConfigurationError);
  });

  it("defaults connector auth to the hosted service", () => {
    const config = loadConnectorAuthRuntimeConfig({});

    expect(config.authServiceUrl).toBe("https://auth.tracesearch.tech");
  });

  it("accepts configured connector auth service URLs", () => {
    const config = loadConnectorAuthRuntimeConfig({
      CONNECTOR_AUTH_SERVICE_URL: "http://localhost:8787",
    });

    expect(config.authServiceUrl).toBe("http://localhost:8787");
  });

  it("parses explicit Slack sync tuning values", () => {
    const config = loadOperationalRuntimeConfig({
      DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      LINEAR_SYNC_PAGE_SIZE: "40",
      LINEAR_SYNC_RETRY_COUNT: "3",
      NOTION_SYNC_PAGE_SIZE: "30",
      NOTION_SYNC_RETRY_COUNT: "4",
      SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
      SLACK_SYNC_PAGE_SIZE: "25",
      SLACK_SYNC_RETRY_COUNT: "2",
      TOKEN_ENCRYPTION_KEY_BASE64: encryptionKey,
    });

    expect(config).toMatchObject({
      authServiceUrl: "https://auth.tracesearch.tech",
      linearPageSize: 40,
      linearRetryCount: 3,
      notionPageSize: 30,
      notionRetryCount: 4,
      slackPageSize: 25,
      slackRetryCount: 2,
      workspaceId: "ws_pilot_1",
    });
  });

  it("defaults Slack sync tuning when omitted", () => {
    const config = loadOperationalRuntimeConfig({
      DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
      TOKEN_ENCRYPTION_KEY_BASE64: encryptionKey,
    });

    expect(config.slackPageSize).toBe(100);
    expect(config.slackRetryCount).toBe(1);
    expect(config.notionPageSize).toBe(50);
    expect(config.notionRetryCount).toBe(1);
    expect(config.linearPageSize).toBe(50);
    expect(config.linearRetryCount).toBe(1);
  });

  it("accepts NEON_DATABASE_URL for operational persistence", () => {
    const config = loadOperationalRuntimeConfig({
      NEON_DATABASE_URL: "postgres://skilllayer:skilllayer@localhost:5432/skilllayer",
      SKILLLAYER_WORKSPACE_ID: "ws_pilot_1",
      SLACK_SYNC_PAGE_SIZE: "25",
      SLACK_SYNC_RETRY_COUNT: "2",
      TOKEN_ENCRYPTION_KEY_BASE64: encryptionKey,
    });

    expect(config.databaseUrl).toBe("postgres://skilllayer:skilllayer@localhost:5432/skilllayer");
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
      LINEAR_CLIENT_ID: "",
      LINEAR_CLIENT_SECRET: "",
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
