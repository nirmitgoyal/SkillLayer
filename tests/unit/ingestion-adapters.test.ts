import { describe, expect, it } from "vitest";
import {
  ingestGmail,
  ingestLinear,
  ingestNotion,
  ingestSlack,
} from "@/lib/ingestion/adapters";
import type { ConnectorAccountRecord } from "@/lib/domain/types";

const account: ConnectorAccountRecord = {
  id: "acct_1",
  source: "slack",
  externalAccountId: "external_1",
  externalAccountName: "Support",
  encryptedAccessToken: "plain:access-token",
  encryptedRefreshToken: "plain:refresh-token",
  scopes: ["read"],
  expiresAt: "2026-05-29T00:00:00Z",
  createdAt: "2026-04-29T00:00:00Z",
  updatedAt: "2026-04-29T00:00:00Z",
};

describe("source ingestion adapters", () => {
  it("normalizes Slack messages into source objects and evidence chunks", async () => {
    const fetcher = async () =>
      Response.json({
        ok: true,
        messages: [
          {
            ts: "1714370400.000000",
            text: "Refunds above $500 require manager approval.",
            user: "U123",
          },
        ],
      });

    const result = await ingestSlack({
      account,
      accessToken: "access-token",
      workspaceId: "ws_1",
      channelIds: ["C123"],
      fetcher,
    });

    expect(result.objects[0]).toMatchObject({
      sourceId: "src_slack_support",
      externalId: "C123:1714370400.000000",
      type: "message",
    });
    expect(result.evidence[0]?.text).toContain("$500");
  });

  it("recursively normalizes Notion page blocks", async () => {
    const fetcher = async (input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.endsWith("/v1/search")) {
        return Response.json({
          results: [
            {
              object: "page",
              id: "page_1",
              url: "https://notion.example/page_1",
              properties: {
                title: {
                  title: [{ plain_text: "Refund Policy" }],
                },
              },
              last_edited_time: "2026-04-29T00:00:00Z",
            },
          ],
          has_more: false,
        });
      }
      return Response.json({
        results: [
          {
            id: "block_1",
            type: "paragraph",
            paragraph: {
              rich_text: [
                { plain_text: "Refunds above $1 require manager approval." },
              ],
            },
            has_children: false,
          },
        ],
        has_more: false,
      });
    };

    const result = await ingestNotion({
      account: { ...account, source: "notion" },
      accessToken: "access-token",
      workspaceId: "ws_1",
      fetcher,
    });

    expect(result.objects[0]?.title).toBe("Refund Policy");
    expect(result.evidence[0]?.text).toContain("$1");
  });

  it("normalizes Gmail messages into source objects", async () => {
    const fetcher = async (input: RequestInfo | URL) => {
      const url = input.toString();
      if (url.includes("/messages?")) {
        return Response.json({
          messages: [{ id: "msg_1", threadId: "thread_1" }],
        });
      }
      return Response.json({
        id: "msg_1",
        threadId: "thread_1",
        snippet: "Customer asks about a refund",
        payload: {
          headers: [
            { name: "Subject", value: "Refund request" },
            { name: "From", value: "customer@example.com" },
          ],
        },
      });
    };

    const result = await ingestGmail({
      account: { ...account, source: "gmail" },
      accessToken: "access-token",
      workspaceId: "ws_1",
      query: "refund",
      fetcher,
    });

    expect(result.objects[0]).toMatchObject({
      externalId: "msg_1",
      title: "Refund request",
      type: "email",
    });
  });

  it("normalizes Linear issues and comments into source objects", async () => {
    const fetcher = async () =>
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
                createdAt: "2026-04-29T00:00:00Z",
                updatedAt: "2026-04-29T00:00:00Z",
                comments: {
                  nodes: [{ id: "comment_1", body: "Needs product owner." }],
                },
              },
            ],
          },
        },
      });

    const result = await ingestLinear({
      account: { ...account, source: "linear" },
      accessToken: "access-token",
      workspaceId: "ws_1",
      fetcher,
    });

    expect(result.objects[0]).toMatchObject({
      externalId: "lin_1",
      type: "ticket",
      title: "Technical handoff",
    });
    expect(result.evidence[0]?.text).toContain("Escalate product bug");
  });
});
