import { beforeEach, describe, expect, it, vi } from "vitest";
import { GET as reviewsGET } from "@/app/api/reviews/route";
import { POST as resolveConflictPOST } from "@/app/api/reviews/refund/resolve-conflict/route";
import { POST as approvePOST } from "@/app/api/reviews/refund/approve/route";
import {
  POST as connectorStartPOST,
  handleConnectorStartPOST,
} from "@/app/api/connectors/[source]/start/route";
import { handleConnectorClaimPOST } from "@/app/api/connectors/[source]/claim/route";
import { handleConnectorRefreshPOST } from "@/app/api/connectors/[source]/refresh/route";
import { GET as sourcesGET, handleSourcesGET } from "@/app/api/sources/route";
import { handleSkillsGET } from "@/app/api/skills/route";
import { handleSaveDraftPOST } from "@/app/api/skills/[skillId]/save-draft/route";
import { handleCommitPOST } from "@/app/api/skills/[skillId]/commit/route";
import { handleSyncPOST } from "@/app/api/sync/run/route";
import { resetDemoRuntime } from "@/lib/runtime/demo-state";
import { encryptConnectorToken } from "@/lib/connectors/tokens";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import { buildRefundSkill, compileSkillToYaml } from "@/lib/skills/schema";
import type { ConnectorAccountRecord } from "@/lib/domain/types";

vi.mock("@/lib/auth/api-route", () => ({
  rejectUnauthorizedApiRequest: async () => null,
}));

function jsonRequest(path: string, body: Record<string, unknown>): Request {
  return new Request(`http://localhost${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function getRequest(path: string): Request {
  return new Request(`http://localhost${path}`, {
    method: "GET",
  });
}

const encryptionKey = Buffer.alloc(32, 8).toString("base64");

const connectorStartEnvNames = [
  "CONNECTOR_AUTH_BASE_URL",
  "CONNECTOR_AUTH_SERVICE_URL",
  "DATABASE_URL",
  "LINEAR_SYNC_PAGE_SIZE",
  "LINEAR_SYNC_RETRY_COUNT",
  "NOTION_SYNC_PAGE_SIZE",
  "NOTION_SYNC_RETRY_COUNT",
  "SKILLLAYER_WORKSPACE_ID",
  "SLACK_AUTH_SERVICE_URL",
  "SLACK_SYNC_PAGE_SIZE",
  "SLACK_SYNC_RETRY_COUNT",
  "TOKEN_ENCRYPTION_KEY_BASE64",
] as const;

type ConnectorStartEnvName = (typeof connectorStartEnvNames)[number];

function captureEnv(names: readonly ConnectorStartEnvName[]): Record<ConnectorStartEnvName, string | undefined> {
  const snapshot: Partial<Record<ConnectorStartEnvName, string | undefined>> = {};
  for (const name of names) {
    snapshot[name] = process.env[name];
  }
  return snapshot as Record<ConnectorStartEnvName, string | undefined>;
}

function clearEnv(names: readonly ConnectorStartEnvName[]): void {
  for (const name of names) {
    delete process.env[name];
  }
}

function restoreEnv(snapshot: Record<ConnectorStartEnvName, string | undefined>): void {
  for (const [name, value] of Object.entries(snapshot)) {
    if (value === undefined) {
      delete process.env[name];
    } else {
      process.env[name] = value;
    }
  }
}

describe("MVP route surface", () => {
  beforeEach(() => {
    resetDemoRuntime();
  });

  it("lists review queue states and blocks approval before conflict resolution", async () => {
    const response = await reviewsGET(getRequest("/api/reviews"));
    const body = await response.json();

    expect(body.items.map((item: { reviewState: string }) => item.reviewState)).toEqual([
      "conflict_detected",
      "stale",
      "needs_owner",
      "needs_evidence",
    ]);

    const approveResponse = await approvePOST(jsonRequest("/api/reviews/refund/approve", {}));
    expect(approveResponse.status).toBe(409);
  });

  it("resolves the refund conflict and approves v1", async () => {
    const resolveResponse = await resolveConflictPOST(
      jsonRequest("/api/reviews/refund/resolve-conflict", {
        resolution: "keep_doc_rule",
      }),
    );
    expect(resolveResponse.status).toBe(200);
    expect((await resolveResponse.json()).item.canApprove).toBe(true);

    const approveResponse = await approvePOST(jsonRequest("/api/reviews/refund/approve", {}));
    expect(approveResponse.status).toBe(200);
    const approveBody = await approveResponse.json();
    expect(approveBody.message).toBe("Approved skill v1 is now available to agents.");
    expect(approveBody.skill.status).toBe("approved");
  });

  it("builds connector start URLs through the hosted OAuth adapter", async () => {
    const response = await handleConnectorStartPOST(
      jsonRequest("/api/connectors/slack/start", {
        state: "caller_controlled_state",
        sessionId: "caller_controlled_session",
      }),
      { params: Promise.resolve({ source: "slack" }) },
      { authServiceUrl: "https://auth.tracesearch.tech" },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.authorizationUrl).toContain("https://auth.tracesearch.tech/slack/oauth/start");
    expect(body.authorizationUrl).not.toContain("required_scopes=");
    expect(body.authorizationUrl).not.toContain("caller_controlled_state");
    expect(body.authorizationUrl).not.toContain("caller_controlled_session");
    expect(body.source).toBe("slack");
    expect(body.state).toMatch(/^state_slack_/);
    expect(body.sessionId).toMatch(/^session_slack_/);
    expect(body.state).not.toBe("state_slack_demo");
    expect(body.state).not.toBe("caller_controlled_state");
    expect(body.sessionId).not.toBe("caller_controlled_session");
  });

  it("builds Notion connector start URLs through the hosted OAuth adapter", async () => {
    const response = await handleConnectorStartPOST(
      jsonRequest("/api/connectors/notion/start", {}),
      { params: Promise.resolve({ source: "notion" }) },
      { authServiceUrl: "https://auth.tracesearch.tech" },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.authorizationUrl).toContain("https://auth.tracesearch.tech/notion/oauth/start");
    expect(body.source).toBe("notion");
    expect(body.state).toMatch(/^state_notion_/);
    expect(body.sessionId).toMatch(/^session_notion_/);
  });

  it("builds Linear connector start URLs through the hosted OAuth adapter", async () => {
    const response = await handleConnectorStartPOST(
      jsonRequest("/api/connectors/linear/start", {}),
      { params: Promise.resolve({ source: "linear" }) },
      { authServiceUrl: "https://auth.tracesearch.tech" },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.authorizationUrl).toContain("https://auth.tracesearch.tech/linear/oauth/start");
    expect(body.source).toBe("linear");
    expect(body.state).toMatch(/^state_linear_/);
    expect(body.sessionId).toMatch(/^session_linear_/);
  });

  it("starts hosted OAuth without operational persistence env", async () => {
    const envSnapshot = captureEnv(connectorStartEnvNames);
    clearEnv(connectorStartEnvNames);
    try {
      const response = await connectorStartPOST(
        jsonRequest("/api/connectors/slack/start", {}),
        { params: Promise.resolve({ source: "slack" }) },
      );

      expect(response.status).toBe(200);
      const body = await response.json();
      expect(body.authorizationUrl).toContain("https://auth.tracesearch.tech/slack/oauth/start");
      expect(body.authorizationUrl).not.toContain("required_scopes=");
      expect(body.state).toMatch(/^state_slack_/);
      expect(body.sessionId).toMatch(/^session_slack_/);
    } finally {
      restoreEnv(envSnapshot);
    }
  });

  it("returns 202 while hosted OAuth claims are pending", async () => {
    const repository = createDemoRepository();
    const response = await handleConnectorClaimPOST(
      jsonRequest("/api/connectors/slack/claim", {
        state: "state_123",
        sessionId: "session_123",
      }),
      { params: Promise.resolve({ source: "slack" }) },
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () => Response.json({ ready: false }),
        repository,
        workspaceId: "ws_demo",
      },
    );

    expect(response.status).toBe(202);
    expect(await response.json()).toEqual({ ready: false, source: "slack" });
  });

  it("claims and refreshes connector accounts through hosted OAuth", async () => {
    const repository = createDemoRepository();
    const claimResponse = await handleConnectorClaimPOST(
      jsonRequest("/api/connectors/slack/claim", {
        state: "state_123",
        sessionId: "session_123",
      }),
      { params: Promise.resolve({ source: "slack" }) },
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            ready: true,
            accessToken: "access-token",
            refreshToken: "refresh-token",
            expiresAt: 1_800_000_000_000,
            teamId: "T123",
            teamName: "Support",
            userId: "U123",
            scope: ["channels:history"],
          }),
        repository,
        workspaceId: "ws_demo",
      },
    );
    expect(claimResponse.status).toBe(200);
    expect((await claimResponse.json()).account.externalAccountName).toBe("Support");

    const refreshResponse = await handleConnectorRefreshPOST(
      jsonRequest("/api/connectors/slack/refresh", {}),
      { params: Promise.resolve({ source: "slack" }) },
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            accessToken: "new-access-token",
            refreshToken: "new-refresh-token",
            expiresAt: 1_800_000_100_000,
            scope: ["channels:history"],
          }),
        repository,
      },
    );
    expect(refreshResponse.status).toBe(200);
    expect((await refreshResponse.json()).account.expiresAt).toBe(
      "2027-01-15T08:01:40.000Z",
    );
  });

  it("claims Notion accounts through hosted OAuth", async () => {
    const repository = createDemoRepository();
    const claimResponse = await handleConnectorClaimPOST(
      jsonRequest("/api/connectors/notion/claim", {
        state: "state_notion",
        sessionId: "session_notion",
      }),
      { params: Promise.resolve({ source: "notion" }) },
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            ready: true,
            accessToken: "notion-access-token",
            refreshToken: "",
            expiresAt: 2_100_000_000_000,
            botId: "bot_123",
            workspaceId: "workspace_123",
            workspaceName: "Support Wiki",
            scope: [],
          }),
        repository,
        workspaceId: "ws_demo",
      },
    );

    expect(claimResponse.status).toBe(200);
    expect((await claimResponse.json()).account).toMatchObject({
      source: "notion",
      externalAccountId: "workspace_123",
      externalAccountName: "Support Wiki",
    });
  });

  it("claims Linear accounts through hosted OAuth", async () => {
    const repository = createDemoRepository();
    const claimResponse = await handleConnectorClaimPOST(
      jsonRequest("/api/connectors/linear/claim", {
        state: "state_linear",
        sessionId: "session_linear",
      }),
      { params: Promise.resolve({ source: "linear" }) },
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            ready: true,
            accessToken: "linear-access-token",
            refreshToken: "linear-refresh-token",
            expiresAt: 1_900_000_000_000,
            userId: "user_123",
            userName: "Ada Lovelace",
            userEmail: "ada@example.com",
            scope: ["read"],
          }),
        repository,
        workspaceId: "ws_demo",
      },
    );

    expect(claimResponse.status).toBe(200);
    expect((await claimResponse.json()).account).toMatchObject({
      source: "linear",
      externalAccountId: "ada@example.com",
      externalAccountName: "Ada Lovelace",
    });
  });

  it("lists persisted sources from the route repository", async () => {
    const repository = createDemoRepository();
    const response = await handleSourcesGET({ repository });

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.sources.find((source: { type: string }) => source.type === "slack")).toMatchObject({
      displayName: "Slack",
      status: "connected",
    });
  });

  it("returns a runtime configuration error when operational source env is not configured", async () => {
    const envSnapshot = captureEnv(connectorStartEnvNames);
    clearEnv(connectorStartEnvNames);
    try {
      const response = await sourcesGET(getRequest("/api/sources"));

      expect(response.status).toBe(500);
      expect(await response.json()).toEqual({
        error: {
          code: "runtime_configuration_error",
          context: { name: "TOKEN_ENCRYPTION_KEY_BASE64" },
          message: "Required runtime environment variable is missing: TOKEN_ENCRYPTION_KEY_BASE64",
        },
      });
    } finally {
      restoreEnv(envSnapshot);
    }
  });

  it("runs a real Slack sync lifecycle through injected dependencies", async () => {
    const repository = createDemoRepository();
    const account: ConnectorAccountRecord = {
      id: "conn_slack_T123",
      source: "slack",
      externalAccountId: "T123",
      externalAccountName: "Support",
      encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
      scopes: ["channels:read", "channels:history"],
      expiresAt: "2027-01-01T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    };
    await repository.saveConnectorAccount(account);

    const response = await handleSyncPOST(jsonRequest("/api/sync/run", {}), {
      authServiceUrl: "https://auth.tracesearch.tech",
      encryptionKeyBase64: encryptionKey,
      fetcher: async (input: RequestInfo | URL) => {
        const url = input.toString();
        if (url.includes("conversations.list")) {
          return Response.json({
            ok: true,
            channels: [{ id: "C123", name: "support", is_channel: true }],
            response_metadata: { next_cursor: "" },
          });
        }
        return Response.json({
          ok: true,
          messages: [{ type: "message", ts: "1714370400.000000", text: "Refund note.", user: "U123" }],
          response_metadata: { next_cursor: "" },
        });
      },
      now: () => new Date("2026-04-30T14:09:04.000Z"),
      linearPageSize: 50,
      linearRetryCount: 0,
      notionPageSize: 50,
      notionRetryCount: 0,
      repository,
      sleep: async () => undefined,
      slackPageSize: 100,
      slackRetryCount: 0,
      workspaceId: "ws_demo",
    });

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.job.status).toBe("completed");
    expect(body.job.objectsIndexed).toBe(1);
  });

  it("runs a real Linear sync lifecycle through injected dependencies", async () => {
    const repository = createDemoRepository();
    const account: ConnectorAccountRecord = {
      id: "conn_ws_demo_linear_ada@example.com",
      source: "linear",
      externalAccountId: "ada@example.com",
      externalAccountName: "Ada Lovelace",
      encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
      scopes: ["read"],
      expiresAt: "2027-01-01T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    };
    await repository.saveConnectorAccount(account);

    const response = await handleSyncPOST(
      jsonRequest("/api/sync/run", { source: "linear" }),
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            data: {
              issues: {
                nodes: [
                  {
                    id: "lin_1",
                    identifier: "SUP-1",
                    title: "Technical handoff",
                    description: "Escalate product bug to engineering.",
                    url: "https://linear.app/acme/issue/SUP-1",
                    createdAt: "2026-04-29T00:00:00.000Z",
                    updatedAt: "2026-04-29T00:00:00.000Z",
                    comments: {
                      nodes: [{ id: "comment_1", body: "Needs product owner." }],
                    },
                  },
                ],
                pageInfo: { hasNextPage: false, endCursor: null },
              },
            },
          }),
        linearPageSize: 50,
        linearRetryCount: 0,
        notionPageSize: 50,
        notionRetryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        repository,
        sleep: async () => undefined,
        slackPageSize: 100,
        slackRetryCount: 0,
        workspaceId: "ws_demo",
      },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.job.status).toBe("completed");
    expect(body.job.objectsIndexed).toBe(1);
  });

  it("runs a real Notion sync lifecycle through injected dependencies", async () => {
    const repository = createDemoRepository();
    const account: ConnectorAccountRecord = {
      id: "conn_notion_workspace_123",
      source: "notion",
      externalAccountId: "workspace_123",
      externalAccountName: "Support Wiki",
      encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
      encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
      scopes: [],
      expiresAt: "2027-01-01T00:00:00.000Z",
      createdAt: "2026-04-29T00:00:00.000Z",
      updatedAt: "2026-04-29T00:00:00.000Z",
    };
    await repository.saveConnectorAccount(account);

    const response = await handleSyncPOST(
      jsonRequest("/api/sync/run", { source: "notion" }),
      {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async (input: RequestInfo | URL) => {
          const url = new URL(input.toString());
          if (url.pathname === "/v1/search") {
            return Response.json({
              results: [
                {
                  object: "page",
                  id: "page_1",
                  url: "https://notion.example/page_1",
                  properties: {
                    Name: {
                      type: "title",
                      title: [{ plain_text: "Refund Policy" }],
                    },
                  },
                  last_edited_time: "2026-04-29T00:00:00.000Z",
                },
              ],
              has_more: false,
              next_cursor: null,
            });
          }
          return Response.json({
            results: [
              {
                id: "block_1",
                type: "paragraph",
                paragraph: {
                  rich_text: [{ plain_text: "Refunds above $1 require approval." }],
                },
                has_children: false,
              },
            ],
            has_more: false,
            next_cursor: null,
          });
        },
        linearPageSize: 50,
        linearRetryCount: 0,
        notionPageSize: 50,
        notionRetryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        repository,
        sleep: async () => undefined,
        slackPageSize: 100,
        slackRetryCount: 0,
        workspaceId: "ws_demo",
      },
    );

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.job.status).toBe("completed");
    expect(body.job.objectsIndexed).toBe(1);
  });

  it("saves draft skills as non-retrievable and commits approved versions", async () => {
    const repository = createDemoRepository();
    const skillId = "customer_ops.refunds.handle_refund_request";
    const draftResponse = await handleSaveDraftPOST(
      jsonRequest(`/api/skills/${skillId}/save-draft`, {
        title: "Handle customer refund request",
        owner: "Support Ops Lead",
        domain: "Customer Operations",
        yaml: compileSkillToYaml(buildRefundSkill("draft", "draft")),
      }),
      { params: Promise.resolve({ skillId }) },
      { repository },
    );

    expect(draftResponse.status).toBe(200);
    expect((await draftResponse.json()).retrievable).toBe(false);

    const commitResponse = await handleCommitPOST(
      jsonRequest(`/api/skills/${skillId}/commit`, {
        title: "Handle customer refund request",
        owner: "Support Ops Lead",
        domain: "Customer Operations",
      }),
      { params: Promise.resolve({ skillId }) },
      {
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        repository,
      },
    );
    expect(commitResponse.status).toBe(200);
    const commitBody = await commitResponse.json();
    expect(commitBody.skill.status).toBe("approved");
    expect(commitBody.skill.version).toBe("1.0.1");

    const skillsResponse = await handleSkillsGET({ repository });
    const skillsBody = await skillsResponse.json();
    const registrySkill = skillsBody.skills.find((item: { id: string }) => item.id === skillId);
    expect(registrySkill.status).toBe("approved");
    expect(registrySkill.version).toBe("1.0.1");
  });
});
