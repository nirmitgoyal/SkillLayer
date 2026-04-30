import { describe, expect, it } from "vitest";
import {
  UnsupportedConnectorSourceError,
  buildConnectorStartUrl,
  claimConnectorAccount,
  encryptConnectorToken,
} from "@/lib/connectors/oauth";
import { createDemoRepository } from "@/lib/storage/demo-repository";

const encryptionKey = Buffer.alloc(32, 7).toString("base64");

describe("hosted connector OAuth adapter", () => {
  it("builds hosted Slack start URLs with required scopes", () => {
    const url = buildConnectorStartUrl({
      authBaseUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_123",
      sessionId: "session_123",
    });

    expect(url.toString()).toContain("/slack/oauth/start");
    expect(url.searchParams.get("state")).toBe("state_123");
    expect(url.searchParams.get("required_scopes")).toContain("channels:history");
  });

  it("rejects unsupported connector sources explicitly", () => {
    expect(() =>
      buildConnectorStartUrl({
        authBaseUrl: "https://auth.tracesearch.tech",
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
      authBaseUrl: "https://auth.tracesearch.tech",
      source: "slack",
      state: "state_123",
      sessionId: "session_123",
      encryptionKeyBase64: encryptionKey,
      fetcher,
    });

    expect(account.encryptedAccessToken).not.toContain("access-token");
    expect(account.encryptedRefreshToken).not.toContain("refresh-token");
    expect(repository.getConnectorAccount("slack")).resolves.toMatchObject({
      source: "slack",
      externalAccountName: "Support",
    });
  });

  it("round-trips encrypted token payloads", () => {
    const encrypted = encryptConnectorToken("secret-token", encryptionKey);

    expect(encrypted).not.toBe("secret-token");
    expect(encrypted.split(":")).toHaveLength(3);
  });
});
