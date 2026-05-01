import { describe, expect, it } from "vitest";
import {
  ConnectorClaimNotReadyError,
  UnsupportedConnectorSourceError,
  buildConnectorAuthStartUrl,
  claimConnectorAccount,
  refreshStoredConnectorAccount,
} from "@/lib/connectors/auth-service";
import { decryptConnectorToken, encryptConnectorToken } from "@/lib/connectors/tokens";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import type { ConnectorAccountRecord } from "@/lib/domain/types";

const encryptionKey = Buffer.alloc(32, 7).toString("base64");

describe("connector auth service client", () => {
  it("builds hosted Slack start URLs without provider-owned scope policy", () => {
    const url = buildConnectorAuthStartUrl({
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_123",
      sessionId: "session_123",
    });

    expect(url.toString()).toContain("/slack/oauth/start");
    expect(url.searchParams.get("state")).toBe("state_123");
    expect(url.searchParams.get("required_scopes")).toBeNull();
  });

  it("builds hosted Notion start URLs through connector-auth-service", () => {
    const url = buildConnectorAuthStartUrl({
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "notion",
      state: "state_123",
      sessionId: "session_123",
    });

    expect(url.toString()).toContain("/notion/oauth/start");
    expect(url.searchParams.get("state")).toBe("state_123");
    expect(url.searchParams.get("session_id")).toBe("session_123");
    expect(url.searchParams.get("required_scopes")).toBeNull();
  });

  it("builds hosted Linear start URLs through connector-auth-service", () => {
    const url = buildConnectorAuthStartUrl({
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "linear",
      state: "state_123",
      sessionId: "session_123",
    });

    expect(url.toString()).toContain("/linear/oauth/start");
    expect(url.searchParams.get("state")).toBe("state_123");
    expect(url.searchParams.get("session_id")).toBe("session_123");
    expect(url.searchParams.get("required_scopes")).toBeNull();
  });

  it("rejects unsupported connector sources explicitly", () => {
    expect(() =>
      buildConnectorAuthStartUrl({
        authServiceUrl: "https://auth.tracesearch.tech",
        source: "google_sheets",
        state: "state",
        sessionId: "session",
      }),
    ).toThrow(UnsupportedConnectorSourceError);
  });

  it("encrypts claimed connector tokens before storing them", async () => {
    const repository = createDemoRepository();
    const fetcher = async () =>
      new Response(
        JSON.stringify({
          ready: true,
          accessToken: "access-token",
          refreshToken: "refresh-token",
          expiresAt: 1_800_000_000_000,
          teamId: "T123",
          teamName: "Support",
          userId: "U123",
          scope: ["channels:history"],
        }),
      );

    const account = await claimConnectorAccount(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_123",
      sessionId: "session_123",
      workspaceId: "ws_demo",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(account.encryptedAccessToken).not.toContain("access-token");
    expect(account.encryptedRefreshToken).not.toContain("refresh-token");
    expect(decryptConnectorToken(account.encryptedAccessToken, encryptionKey)).toBe("access-token");
    expect(decryptConnectorToken(account.encryptedRefreshToken, encryptionKey)).toBe("refresh-token");
    expect(repository.getConnectorAccount("slack")).resolves.toMatchObject({
      source: "slack",
      externalAccountName: "Support",
    });
  });

  it("namespaces claimed connector account ids by workspace", async () => {
    const alphaRepository = createDemoRepository();
    const betaRepository = createDemoRepository();
    const fetcher = async () =>
      Response.json({
        ready: true,
        accessToken: "access-token",
        refreshToken: "refresh-token",
        expiresAt: 1_800_000_000_000,
        teamId: "T123",
        teamName: "Support",
        scope: ["channels:history"],
      });

    const alphaAccount = await claimConnectorAccount(alphaRepository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_alpha",
      sessionId: "session_alpha",
      workspaceId: "ws_alpha",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });
    const betaAccount = await claimConnectorAccount(betaRepository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_beta",
      sessionId: "session_beta",
      workspaceId: "ws_beta",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(alphaAccount.id).toBe("conn_ws_alpha_slack_T123");
    expect(betaAccount.id).toBe("conn_ws_beta_slack_T123");
  });

  it("stores Notion claims with workspace identity and valid empty refresh tokens", async () => {
    const repository = createDemoRepository();
    const fetcher = async () =>
      Response.json({
        ready: true,
        accessToken: "notion-access-token",
        refreshToken: "",
        expiresAt: 2_100_000_000_000,
        botId: "bot_123",
        workspaceId: "workspace_123",
        workspaceName: "Support Wiki",
        scope: [],
      });

    const account = await claimConnectorAccount(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "notion",
      state: "state_notion",
      sessionId: "session_notion",
      workspaceId: "ws_demo",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(account.id).toBe("conn_ws_demo_notion_workspace_123");
    expect(account.externalAccountId).toBe("workspace_123");
    expect(account.externalAccountName).toBe("Support Wiki");
    expect(decryptConnectorToken(account.encryptedAccessToken, encryptionKey)).toBe(
      "notion-access-token",
    );
    expect(decryptConnectorToken(account.encryptedRefreshToken, encryptionKey)).toBe("");
  });

  it("stores Linear claims with user identity and encrypted rotating tokens", async () => {
    const repository = createDemoRepository();
    const fetcher = async () =>
      Response.json({
        ready: true,
        accessToken: "linear-access-token",
        refreshToken: "linear-refresh-token",
        expiresAt: 1_900_000_000_000,
        userId: "user_123",
        userName: "Ada Lovelace",
        userEmail: "ada@example.com",
        scope: ["read"],
      });

    const account = await claimConnectorAccount(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "linear",
      state: "state_linear",
      sessionId: "session_linear",
      workspaceId: "ws_demo",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(account.id).toBe("conn_ws_demo_linear_ada@example.com");
    expect(account.externalAccountId).toBe("ada@example.com");
    expect(account.externalAccountName).toBe("Ada Lovelace");
    expect(account.scopes).toEqual(["read"]);
    expect(decryptConnectorToken(account.encryptedAccessToken, encryptionKey)).toBe(
      "linear-access-token",
    );
    expect(decryptConnectorToken(account.encryptedRefreshToken, encryptionKey)).toBe(
      "linear-refresh-token",
    );
  });

  it("round-trips encrypted token payloads", () => {
    const encrypted = encryptConnectorToken("secret-token", encryptionKey);

    expect(encrypted).not.toBe("secret-token");
    expect(encrypted.split(":")).toHaveLength(3);
    expect(decryptConnectorToken(encrypted, encryptionKey)).toBe("secret-token");
  });

  it("raises a typed not-ready error when the hosted claim is pending", async () => {
    const repository = createDemoRepository();
    const fetcher = async () => Response.json({ ready: false });

    await expect(
      claimConnectorAccount(repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        source: "slack",
        state: "state_123",
        sessionId: "session_123",
        workspaceId: "ws_demo",
        encryptionKeyBase64: encryptionKey,
        fetcher,
      }),
    ).rejects.toBeInstanceOf(ConnectorClaimNotReadyError);
  });

  it("refreshes stored connector accounts without accepting a client refresh token", async () => {
    const repository = createDemoRepository();
    const existingAccount: ConnectorAccountRecord = {
      id: "conn_slack_T123",
      source: "slack",
      externalAccountId: "T123",
      externalAccountName: "Support",
      encryptedAccessToken: encryptConnectorToken("old-access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("old-refresh-token", encryptionKey),
      scopes: ["channels:history"],
      expiresAt: "2026-04-29T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    };
    await repository.saveConnectorAccount(existingAccount);

    const fetcher = async (_input: RequestInfo | URL, init?: RequestInit) => {
      expect(String(init?.body)).toContain("old-refresh-token");
      return Response.json({
        accessToken: "new-access-token",
        refreshToken: "new-refresh-token",
        expiresAt: 1_800_000_000_000,
        scope: ["channels:history", "channels:read"],
      });
    };

    const refreshed = await refreshStoredConnectorAccount(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "slack",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(decryptConnectorToken(refreshed.encryptedAccessToken, encryptionKey)).toBe(
      "new-access-token",
    );
    expect(decryptConnectorToken(refreshed.encryptedRefreshToken, encryptionKey)).toBe(
      "new-refresh-token",
    );
  });

  it("refreshes stored Linear connector accounts through the hosted Linear route", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount({
      id: "conn_ws_demo_linear_ada@example.com",
      source: "linear",
      externalAccountId: "ada@example.com",
      externalAccountName: "Ada Lovelace",
      encryptedAccessToken: encryptConnectorToken("old-linear-access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("old-linear-refresh-token", encryptionKey),
      scopes: ["read"],
      expiresAt: "2026-04-29T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    });

    const refreshed = await refreshStoredConnectorAccount(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      source: "linear",
      encryptionKeyBase64: encryptionKey,
      fetcher: async (input: RequestInfo | URL, init?: RequestInit) => {
        expect(input.toString()).toBe("https://auth.tracesearch.tech/linear/oauth/refresh");
        expect(String(init?.body)).toContain("old-linear-refresh-token");
        return Response.json({
          accessToken: "new-linear-access-token",
          refreshToken: "new-linear-refresh-token",
          expiresAt: 1_900_000_000_000,
          scope: ["read"],
        });
      },
    });

    expect(decryptConnectorToken(refreshed.encryptedAccessToken, encryptionKey)).toBe(
      "new-linear-access-token",
    );
    expect(decryptConnectorToken(refreshed.encryptedRefreshToken, encryptionKey)).toBe(
      "new-linear-refresh-token",
    );
  });

  it("rejects refresh for connector accounts without refresh tokens", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount({
      id: "conn_ws_demo_notion_workspace_123",
      source: "notion",
      externalAccountId: "workspace_123",
      externalAccountName: "Support Wiki",
      encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("", encryptionKey),
      scopes: [],
      expiresAt: "2026-04-29T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    });

    await expect(
      refreshStoredConnectorAccount(repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        source: "notion",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () => Response.json({}),
      }),
    ).rejects.toMatchObject({
      code: "validation_failure",
      context: { source: "notion" },
    });
  });
});
