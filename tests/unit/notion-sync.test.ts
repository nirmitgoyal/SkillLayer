import { describe, expect, it } from "vitest";
import { encryptConnectorToken } from "@/lib/connectors/tokens";
import { SourceRateLimitError } from "@/lib/domain/errors";
import type { ConnectorAccountRecord } from "@/lib/domain/types";
import { createDemoRepository } from "@/lib/storage/demo-repository";
import { runNotionSync } from "@/lib/sync/notion";

const encryptionKey = Buffer.alloc(32, 6).toString("base64");
const testWorkspaceId = "ws_support";

function notionAccount(expiresAt: string): ConnectorAccountRecord {
  return {
    id: "conn_notion_workspace_123",
    source: "notion",
    externalAccountId: "workspace_123",
    externalAccountName: "Support Wiki",
    encryptedAccessToken: encryptConnectorToken("access-token", encryptionKey),
    encryptedRefreshToken: encryptConnectorToken("refresh-token", encryptionKey),
    scopes: [],
    expiresAt,
    createdAt: "2026-04-29T00:00:00.000Z",
    updatedAt: "2026-04-29T00:00:00.000Z",
  };
}

function notionSourceId(workspaceId: string): string {
  return `src_${workspaceId}_notion_workspace_123`;
}

function authorizationHeader(init: RequestInit | undefined): string {
  const headers = new Headers(init?.headers);
  return headers.get("Authorization") ?? "";
}

describe("Notion sync", () => {
  it("paginates page search, recursively extracts blocks, and namespaces generated ids", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(notionAccount("2027-01-01T00:00:00.000Z"));
    const searchBodies: Array<Record<string, unknown>> = [];

    const fetcher = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = new URL(input.toString());
      if (url.pathname === "/v1/search") {
        const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
        searchBodies.push(body);
        if (!body.start_cursor) {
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
                created_time: "2026-04-28T00:00:00.000Z",
                last_edited_time: "2026-04-29T00:00:00.000Z",
              },
            ],
            has_more: true,
            next_cursor: "next-search-page",
          });
        }
        return Response.json({
          results: [
            {
              object: "page",
              id: "page_2",
              url: "https://notion.example/page_2",
              properties: {
                Name: {
                  type: "title",
                  title: [{ plain_text: "Empty Page" }],
                },
              },
              last_edited_time: "2026-04-29T00:00:00.000Z",
            },
          ],
          has_more: false,
          next_cursor: null,
        });
      }
      if (url.pathname === "/v1/blocks/page_1/children") {
        return Response.json({
          results: [
            {
              id: "block_paragraph",
              type: "paragraph",
              paragraph: {
                rich_text: [{ plain_text: "Refunds above $1 require approval." }],
              },
              has_children: false,
            },
            {
              id: "block_toggle",
              type: "toggle",
              toggle: {
                rich_text: [],
              },
              has_children: true,
            },
          ],
          has_more: false,
          next_cursor: null,
        });
      }
      if (url.pathname === "/v1/blocks/block_toggle/children") {
        return Response.json({
          results: [
            {
              id: "block_child",
              type: "paragraph",
              paragraph: {
                rich_text: [{ plain_text: "Enterprise refunds require finance." }],
              },
              has_children: false,
            },
          ],
          has_more: false,
          next_cursor: null,
        });
      }
      return Response.json({ results: [], has_more: false, next_cursor: null });
    };

    const job = await runNotionSync(repository, {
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
      (item) => item.id === notionSourceId(testWorkspaceId),
    );
    const evidence = (await repository.listEvidence()).find((item) =>
      item.sourceObjectId.startsWith(`obj_${notionSourceId(testWorkspaceId)}_`),
    );

    expect(job.status).toBe("completed");
    expect(job.id).toBe("sync_ws_support_notion_2026-04-30T14:09:04.000Z");
    expect(job.objectsIndexed).toBe(1);
    expect(source).toMatchObject({
      type: "notion",
      status: "connected",
      displayName: "Support Wiki",
      objectCount: 1,
    });
    expect(evidence).toMatchObject({
      id: expect.stringMatching(/^ev_src_ws_support_notion_workspace_123_/),
      title: "Refund Policy",
      text: "Refunds above $1 require approval.\nEnterprise refunds require finance.",
    });
    expect(searchBodies[0]?.page_size).toBe(2);
    expect(searchBodies[1]?.start_cursor).toBe("next-search-page");
  });

  it("refreshes expired Notion tokens before reading Notion APIs", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(notionAccount("2026-04-01T00:00:00.000Z"));
    const authorizationHeaders: string[] = [];

    const fetcher = async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = input.toString();
      if (url.endsWith("/notion/oauth/refresh")) {
        return Response.json({
          accessToken: "refreshed-access-token",
          refreshToken: "refreshed-refresh-token",
          expiresAt: 1_800_000_000_000,
          scope: [],
        });
      }
      authorizationHeaders.push(authorizationHeader(init));
      return Response.json({ results: [], has_more: false, next_cursor: null });
    };

    await runNotionSync(repository, {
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

  it("records Notion rate limits and raises after configured retries", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(notionAccount("2027-01-01T00:00:00.000Z"));
    let calls = 0;

    await expect(
      runNotionSync(repository, {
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
      (item) => item.id === notionSourceId(testWorkspaceId),
    );
    expect(calls).toBe(2);
    expect(source).toMatchObject({
      status: "paused",
      rateLimitedUntil: "2026-04-30T14:09:11.000Z",
    });
  });

  it("raises Notion non-2xx responses with source context", async () => {
    const repository = createDemoRepository();
    await repository.saveConnectorAccount(notionAccount("2027-01-01T00:00:00.000Z"));

    await expect(
      runNotionSync(repository, {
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
        source: "notion",
        status: 500,
        responseBody: "upstream failed",
      },
    });

    const source = (await repository.listSources()).find(
      (item) => item.id === notionSourceId(testWorkspaceId),
    );
    expect(source).toMatchObject({
      status: "error",
      rateLimitedUntil: null,
    });
  });
});
