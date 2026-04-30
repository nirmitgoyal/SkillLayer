import { describe, expect, it } from "vitest";
import { SourceRateLimitError } from "@/lib/domain/errors";
import type { ConnectorAccountRecord, SourceRecord, SyncJobRecord } from "@/lib/domain/types";
import { encryptConnectorToken } from "@/lib/connectors/tokens";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import type { SkillLayerRepository } from "@/lib/storage/repository";
import { runSlackSync } from "@/lib/sync/slack";

const encryptionKey = Buffer.alloc(32, 9).toString("base64");
const testWorkspaceId = "ws_support";

function slackAccount(expiresAt: string): ConnectorAccountRecord {
  return {
    id: "conn_slack_T123",
    source: "slack",
    externalAccountId: "T123",
    externalAccountName: "Support Workspace",
    encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
    encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
    scopes: ["channels:read", "channels:history", "im:read", "im:history"],
    expiresAt,
    createdAt: "2026-04-29T00:00:00.000Z",
    updatedAt: "2026-04-29T00:00:00.000Z",
  };
}

function slackSourceId(workspaceId: string): string {
  return `src_${workspaceId}_slack_T123`;
}

function syncedSlackSource(sourceId: string, lastSyncAt: string): SourceRecord {
  return {
    id: sourceId,
    type: "slack",
    displayName: "Support Workspace",
    status: "connected",
    scope: ["channels:read", "channels:history", "im:read", "im:history"],
    objectCount: 3,
    permissionsMode: "source_acl",
    lastSyncAt,
    rateLimitedUntil: null,
  };
}

function recordSyncJobs(repository: SkillLayerRepository): {
  repository: SkillLayerRepository;
  savedJobs: SyncJobRecord[];
} {
  const savedJobs: SyncJobRecord[] = [];
  return {
    repository: {
      ...repository,
      async saveSyncJob(job: SyncJobRecord): Promise<SyncJobRecord> {
        savedJobs.push(structuredClone(job));
        return repository.saveSyncJob(job);
      },
    },
    savedJobs,
  };
}

describe("Slack sync", () => {
  it("discovers all visible conversations and paginates message history", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
    const requestedUrls: string[] = [];
    const fetcher = async (input: RequestInfo | URL) => {
      const url = new URL(input.toString());
      requestedUrls.push(url.toString());
      if (url.pathname.endsWith("/conversations.list")) {
        if (!url.searchParams.get("cursor")) {
          return Response.json({
            ok: true,
            channels: [{ id: "C123", name: "support", is_channel: true }],
            response_metadata: { next_cursor: "next-list-page" },
          });
        }
        return Response.json({
          ok: true,
          channels: [{ id: "D123", name: "direct-message", is_im: true }],
          response_metadata: { next_cursor: "" },
        });
      }
      if (url.searchParams.get("channel") === "C123" && !url.searchParams.get("cursor")) {
        return Response.json({
          ok: true,
          messages: [
            { type: "message", ts: "1714370400.000000", text: "Refunds need review.", user: "U123" },
            { type: "message", ts: "1714370300.000000", text: "   ", user: "U123" },
          ],
          response_metadata: { next_cursor: "next-history-page" },
        });
      }
      if (url.searchParams.get("channel") === "C123") {
        return Response.json({
          ok: true,
          messages: [
            { type: "message", ts: "1714370200.000000", text: "Escalate billing risk.", user: "U456" },
          ],
          response_metadata: { next_cursor: "" },
        });
      }
      return Response.json({
        ok: true,
        messages: [],
        response_metadata: { next_cursor: "" },
      });
    };

    const job = await runSlackSync(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      encryptionKeyBase64: encryptionKey,
      fetcher,
      pageSize: 2,
      retryCount: 0,
      now: () => new Date("2026-04-30T14:09:04.000Z"),
      sleep: async () => undefined,
      workspaceId: testWorkspaceId,
    });

    const sources = await repository.listSources();
    const source = sources.find((item) => item.id === slackSourceId(testWorkspaceId));
    const slackEvidence = (await repository.listEvidence()).filter(
      (item) => item.sourceObjectId.startsWith(`obj_${slackSourceId(testWorkspaceId)}_`),
    );

    expect(job.status).toBe("completed");
    expect(job.objectsIndexed).toBe(2);
    expect(source).toMatchObject({
      type: "slack",
      status: "connected",
      displayName: "Support Workspace",
      objectCount: 2,
    });
    expect(slackEvidence.map((item) => item.text)).toEqual([
      "Refunds need review.",
      "Escalate billing risk.",
    ]);
    expect(requestedUrls.some((url) => url.includes("types=public_channel%2Cprivate_channel%2Cmpim%2Cim"))).toBe(
      true,
    );
    expect(requestedUrls.some((url) => url.includes("cursor=next-history-page"))).toBe(true);
  });

  it("namespaces generated Slack ids by workspace", async () => {
    const syncWorkspace = async (workspaceId: string) => {
      const repository = createDemoRepository();
      await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
      const job = await runSlackSync(repository, {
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
        pageSize: 100,
        retryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId,
      });
      const sources = await repository.listSources();
      const evidence = await repository.listEvidence();
      return {
        job,
        source: sources.find((item) => item.type === "slack" && item.displayName === "Support Workspace"),
        evidence: evidence.find((item) => item.text === "Refund note."),
      };
    };

    const alpha = await syncWorkspace("ws_alpha");
    const beta = await syncWorkspace("ws_beta");

    expect(alpha.job.id).toBe("sync_ws_alpha_slack_2026-04-30T14:09:04.000Z");
    expect(beta.job.id).toBe("sync_ws_beta_slack_2026-04-30T14:09:04.000Z");
    expect(alpha.source?.id).toBe("src_ws_alpha_slack_T123");
    expect(beta.source?.id).toBe("src_ws_beta_slack_T123");
    expect(alpha.evidence?.sourceObjectId).toMatch(/^obj_src_ws_alpha_slack_T123_/);
    expect(beta.evidence?.sourceObjectId).toMatch(/^obj_src_ws_beta_slack_T123_/);
    expect(alpha.evidence?.id).toMatch(/^ev_src_ws_alpha_slack_T123_/);
    expect(beta.evidence?.id).toMatch(/^ev_src_ws_beta_slack_T123_/);
  });

  it("refreshes expired Slack tokens before reading Slack APIs", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(slackAccount("2026-04-01T00:00:00.000Z"));
    const authorizationHeaders: string[] = [];
    const fetcher = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input.toString();
      if (url.endsWith("/slack/oauth/refresh")) {
        return Response.json({
          accessToken: "refreshed-access-token",
          refreshToken: "refreshed-refresh-token",
          expiresAt: 1_800_000_000_000,
          scope: ["channels:read", "channels:history"],
        });
      }
      authorizationHeaders.push(String(init?.headers instanceof Headers ? init.headers.get("Authorization") : (init?.headers as Record<string, string>).Authorization));
      if (url.includes("conversations.list")) {
        return Response.json({ ok: true, channels: [], response_metadata: { next_cursor: "" } });
      }
      return Response.json({ ok: true, messages: [], response_metadata: { next_cursor: "" } });
    };

    await runSlackSync(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      encryptionKeyBase64: encryptionKey,
      fetcher,
      pageSize: 10,
      retryCount: 0,
      now: () => new Date("2026-04-30T14:09:04.000Z"),
      sleep: async () => undefined,
      workspaceId: testWorkspaceId,
    });

    expect(authorizationHeaders).toContain("Bearer refreshed-access-token");
  });

  it("preserves previous Slack last sync timestamp when marking the source syncing", async () => {
    const repository = createDemoRepository();
    const previousLastSyncAt = "2026-04-29T10:00:00.000Z";
    await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
    await repository.saveSourceRecord(syncedSlackSource(slackSourceId(testWorkspaceId), previousLastSyncAt));
    const syncingSnapshots: SourceRecord[] = [];
    const fetcher = async () => {
      const source = (await repository.listSources()).find((item) => item.id === slackSourceId(testWorkspaceId));
      if (!source) {
        throw new Error("Expected seeded Slack source to exist.");
      }
      syncingSnapshots.push(source);
      return Response.json({ ok: true, channels: [], response_metadata: { next_cursor: "" } });
    };

    await runSlackSync(repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      encryptionKeyBase64: encryptionKey,
      fetcher,
      pageSize: 10,
      retryCount: 0,
      now: () => new Date("2026-04-30T14:09:04.000Z"),
      sleep: async () => undefined,
      workspaceId: testWorkspaceId,
    });

    expect(syncingSnapshots[0]).toMatchObject({
      status: "syncing",
      lastSyncAt: previousLastSyncAt,
    });
  });

  it("raises Slack ok=false responses with source context", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
    const recorded = recordSyncJobs(repository);

    await expect(
      runSlackSync(recorded.repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () => Response.json({ ok: false, error: "missing_scope", needed: "channels:read" }),
        pageSize: 10,
        retryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId: testWorkspaceId,
      }),
    ).rejects.toMatchObject({
      code: "upstream_service_error",
      context: {
        source: "slack",
        slackError: "missing_scope",
      },
    });

    const source = (await repository.listSources()).find((item) => item.id === slackSourceId(testWorkspaceId));
    expect(recorded.savedJobs.map((job) => job.status)).toEqual(["started", "error"]);
    expect(recorded.savedJobs.at(-1)).toMatchObject({
      status: "error",
      completedAt: "2026-04-30T14:09:04.000Z",
      objectsIndexed: 0,
    });
    expect(source).toMatchObject({
      status: "error",
      rateLimitedUntil: null,
    });
  });

  it("records Slack rate limits and raises after configured retries", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
    let calls = 0;

    await expect(
      runSlackSync(repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () => {
          calls += 1;
          return new Response("rate limited", {
            status: 429,
            headers: { "Retry-After": "7" },
          });
        },
        pageSize: 10,
        retryCount: 1,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId: testWorkspaceId,
      }),
    ).rejects.toBeInstanceOf(SourceRateLimitError);

    const source = (await repository.listSources()).find((item) => item.id === slackSourceId(testWorkspaceId));
    expect(calls).toBe(2);
    expect(source).toMatchObject({
      status: "paused",
      rateLimitedUntil: "2026-04-30T14:09:11.000Z",
    });
  });

  it("preserves previous Slack last sync timestamp when pausing after a rate limit", async () => {
    const repository = createDemoRepository();
    const previousLastSyncAt = "2026-04-29T10:00:00.000Z";
    await repository.saveConnectorAccount(slackAccount("2027-01-01T00:00:00.000Z"));
    await repository.saveSourceRecord(syncedSlackSource(slackSourceId(testWorkspaceId), previousLastSyncAt));

    await expect(
      runSlackSync(repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          new Response("rate limited", {
            status: 429,
            headers: { "Retry-After": "7" },
          }),
        pageSize: 10,
        retryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId: testWorkspaceId,
      }),
    ).rejects.toBeInstanceOf(SourceRateLimitError);

    const source = (await repository.listSources()).find((item) => item.id === slackSourceId(testWorkspaceId));
    expect(source).toMatchObject({
      status: "paused",
      lastSyncAt: previousLastSyncAt,
      rateLimitedUntil: "2026-04-30T14:09:11.000Z",
    });
  });
});
