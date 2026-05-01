import { describe, expect, it } from "vitest";
import { encryptConnectorToken } from "@/lib/connectors/tokens";
import { SourceRateLimitError } from "@/lib/domain/errors";
import type {
  ConnectorAccountRecord,
  SourceObjectRecord,
  SourceRecord,
  SyncJobRecord,
} from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import { runLinearSync } from "@/lib/sync/linear";

const encryptionKey = Buffer.alloc(32, 9).toString("base64");
const testWorkspaceId = "ws_support";
const linearExternalAccountId = "ada@example.com";

function linearAccount(expiresAt: string): ConnectorAccountRecord {
  return {
    id: "conn_ws_support_linear_ada@example.com",
    source: "linear",
    externalAccountId: linearExternalAccountId,
    externalAccountName: "Ada Lovelace",
    encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
    encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
    scopes: ["read"],
    expiresAt,
    createdAt: "2026-04-29T00:00:00.000Z",
    updatedAt: "2026-04-29T00:00:00.000Z",
  };
}

function linearSourceId(workspaceId: string): string {
  return `src_${workspaceId}_linear_${linearExternalAccountId}`;
}

function syncedLinearSource(sourceId: string, lastSyncAt: string): SourceRecord {
  return {
    id: sourceId,
    type: "linear",
    displayName: "Ada Lovelace",
    status: "connected",
    scope: ["read"],
    objectCount: 1,
    permissionsMode: "source_acl",
    lastSyncAt,
    rateLimitedUntil: null,
  };
}

function authorizationHeader(init: RequestInit | undefined): string {
  const headers = new Headers(init?.headers);
  return headers.get("Authorization") ?? "";
}

function recordLinearWrites(repository: SkillLayerRepository): {
  repository: SkillLayerRepository;
  savedJobs: SyncJobRecord[];
  savedObjects: SourceObjectRecord[];
} {
  const savedJobs: SyncJobRecord[] = [];
  const savedObjects: SourceObjectRecord[] = [];
  return {
    repository: {
      ...repository,
      async saveSourceObject(sourceObject: SourceObjectRecord): Promise<SourceObjectRecord> {
        savedObjects.push(sourceObject);
        return repository.saveSourceObject(sourceObject);
      },
      async saveSyncJob(job: SyncJobRecord): Promise<SyncJobRecord> {
        savedJobs.push(job);
        return repository.saveSyncJob(job);
      },
    },
    savedJobs,
    savedObjects,
  };
}

describe("Linear sync", () => {
  it("paginates visible issues, indexes issue text, and namespaces generated ids", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(linearAccount("2027-01-01T00:00:00.000Z"));
    const recorded = recordLinearWrites(repository);
    const requestBodies: Array<{ variables?: { first?: number; cursor?: string | null } }> = [];

    const fetcher = async (_input: RequestInfo | URL, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as {
        variables?: { first?: number; cursor?: string | null };
      };
      requestBodies.push(body);
      if (body.variables?.cursor === null) {
        return Response.json({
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
              pageInfo: {
                hasNextPage: true,
                endCursor: "cursor-2",
              },
            },
          },
        });
      }
      return Response.json({
        data: {
          issues: {
            nodes: [
              {
                id: "lin_empty",
                identifier: "SUP-EMPTY",
                title: "Empty issue",
                description: "   ",
                url: "https://linear.app/acme/issue/SUP-EMPTY",
                createdAt: "2026-04-29T00:00:00.000Z",
                updatedAt: "2026-04-29T00:00:00.000Z",
                comments: { nodes: [] },
              },
              {
                id: "lin_2",
                identifier: "SUP-2",
                title: "Customer escalation",
                description: "",
                url: "https://linear.app/acme/issue/SUP-2",
                createdAt: "2026-04-29T01:00:00.000Z",
                updatedAt: "2026-04-29T01:30:00.000Z",
                comments: {
                  nodes: [{ id: "comment_2", body: "Customer noted repeated failures." }],
                },
              },
            ],
            pageInfo: {
              hasNextPage: false,
              endCursor: null,
            },
          },
        },
      });
    };

    const job = await runLinearSync(recorded.repository, {
      authServiceUrl: "https://auth.tracesearch.tech",
      encryptionKeyBase64: encryptionKey,
      fetcher,
      pageSize: 2,
      retryCount: 0,
      now: () => new Date("2026-04-30T14:09:04.000Z"),
      sleep: async () => undefined,
      workspaceId: testWorkspaceId,
    });

    const source = (await repository.listSources()).find(
      (item) => item.id === linearSourceId(testWorkspaceId),
    );
    const linearEvidence = (await repository.listEvidence()).filter(
      (item) => item.sourceObjectId.startsWith(`obj_${linearSourceId(testWorkspaceId)}_`),
    );

    expect(job.status).toBe("completed");
    expect(job.id).toBe("sync_ws_support_linear_2026-04-30T14:09:04.000Z");
    expect(job.objectsIndexed).toBe(2);
    expect(source).toMatchObject({
      type: "linear",
      status: "connected",
      displayName: "Ada Lovelace",
      objectCount: 2,
    });
    expect(linearEvidence.map((item) => item.text)).toEqual([
      "Escalate product bug to engineering.\nNeeds product owner.",
      "Customer noted repeated failures.",
    ]);
    expect(linearEvidence[0]).toMatchObject({
      id: expect.stringMatching(/^ev_src_ws_support_linear_ada@example.com_/),
      acl: ["linear:ada@example.com"],
      sourceType: "linear",
      title: "Technical handoff",
    });
    expect(recorded.savedObjects[0]).toMatchObject({
      id: expect.stringMatching(/^obj_src_ws_support_linear_ada@example.com_/),
      acl: ["linear:ada@example.com"],
      contentHash: expect.stringMatching(/^sha256:[a-f0-9]{64}$/),
      type: "ticket",
    });
    expect(requestBodies[0]?.variables).toMatchObject({ first: 2, cursor: null });
    expect(requestBodies[1]?.variables).toMatchObject({ first: 2, cursor: "cursor-2" });
  });

  it("namespaces generated Linear ids by workspace", async () => {
    const syncWorkspace = async (workspaceId: string) => {
      const repository = createDemoRepository();
      await repository.saveConnectorAccount(linearAccount("2027-01-01T00:00:00.000Z"));
      const job = await runLinearSync(repository, {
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
                    title: "Refund handoff",
                    description: "Route refund bug to engineering.",
                    url: "https://linear.app/acme/issue/SUP-1",
                    createdAt: "2026-04-29T00:00:00.000Z",
                    updatedAt: "2026-04-29T00:00:00.000Z",
                    comments: { nodes: [] },
                  },
                ],
                pageInfo: { hasNextPage: false, endCursor: null },
              },
            },
          }),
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
        source: sources.find((item) => item.type === "linear" && item.displayName === "Ada Lovelace"),
        evidence: evidence.find((item) => item.text === "Route refund bug to engineering."),
      };
    };

    const alpha = await syncWorkspace("ws_alpha");
    const beta = await syncWorkspace("ws_beta");

    expect(alpha.job.id).toBe("sync_ws_alpha_linear_2026-04-30T14:09:04.000Z");
    expect(beta.job.id).toBe("sync_ws_beta_linear_2026-04-30T14:09:04.000Z");
    expect(alpha.source?.id).toBe("src_ws_alpha_linear_ada@example.com");
    expect(beta.source?.id).toBe("src_ws_beta_linear_ada@example.com");
    expect(alpha.evidence?.sourceObjectId).toMatch(/^obj_src_ws_alpha_linear_ada@example.com_/);
    expect(beta.evidence?.sourceObjectId).toMatch(/^obj_src_ws_beta_linear_ada@example.com_/);
    expect(alpha.evidence?.id).toMatch(/^ev_src_ws_alpha_linear_ada@example.com_/);
    expect(beta.evidence?.id).toMatch(/^ev_src_ws_beta_linear_ada@example.com_/);
  });

  it("refreshes expired Linear tokens before reading Linear APIs", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(linearAccount("2026-04-01T00:00:00.000Z"));
    const authorizationHeaders: string[] = [];

    const fetcher = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input.toString();
      if (url.endsWith("/linear/oauth/refresh")) {
        return Response.json({
          accessToken: "refreshed-access-token",
          refreshToken: "refreshed-refresh-token",
          expiresAt: 1_800_000_000_000,
          scope: ["read"],
        });
      }
      authorizationHeaders.push(authorizationHeader(init));
      return Response.json({
        data: {
          issues: {
            nodes: [],
            pageInfo: { hasNextPage: false, endCursor: null },
          },
        },
      });
    };

    await runLinearSync(repository, {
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

  it("records Linear rate limits and raises after configured retries", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(linearAccount("2027-01-01T00:00:00.000Z"));
    let calls = 0;

    await expect(
      runLinearSync(repository, {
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

    const source = (await repository.listSources()).find(
      (item) => item.id === linearSourceId(testWorkspaceId),
    );
    expect(calls).toBe(2);
    expect(source).toMatchObject({
      status: "paused",
      rateLimitedUntil: "2026-04-30T14:09:11.000Z",
    });
  });

  it("raises Linear GraphQL errors with source context", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(linearAccount("2027-01-01T00:00:00.000Z"));
    const recorded = recordLinearWrites(repository);

    await expect(
      runLinearSync(recorded.repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () =>
          Response.json({
            errors: [{ message: "missing required scope" }],
          }),
        pageSize: 10,
        retryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId: testWorkspaceId,
      }),
    ).rejects.toMatchObject({
      code: "upstream_service_error",
      context: {
        source: "linear",
        errors: [{ message: "missing required scope" }],
      },
    });

    const source = (await repository.listSources()).find(
      (item) => item.id === linearSourceId(testWorkspaceId),
    );
    expect(recorded.savedJobs.map((job) => job.status)).toEqual(["started", "error"]);
    expect(source).toMatchObject({
      status: "error",
      rateLimitedUntil: null,
    });
  });

  it("raises Linear non-2xx responses with source context", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(linearAccount("2027-01-01T00:00:00.000Z"));
    await repository.saveSourceRecord(syncedLinearSource(linearSourceId(testWorkspaceId), "2026-04-29T10:00:00.000Z"));

    await expect(
      runLinearSync(repository, {
        authServiceUrl: "https://auth.tracesearch.tech",
        encryptionKeyBase64: encryptionKey,
        fetcher: async () => new Response("upstream failed", { status: 500 }),
        pageSize: 10,
        retryCount: 0,
        now: () => new Date("2026-04-30T14:09:04.000Z"),
        sleep: async () => undefined,
        workspaceId: testWorkspaceId,
      }),
    ).rejects.toMatchObject({
      code: "upstream_service_error",
      context: {
        source: "linear",
        status: 500,
        responseBody: "upstream failed",
      },
    });

    const source = (await repository.listSources()).find(
      (item) => item.id === linearSourceId(testWorkspaceId),
    );
    expect(source).toMatchObject({
      status: "error",
      lastSyncAt: "2026-04-29T10:00:00.000Z",
      rateLimitedUntil: null,
    });
  });
});
