import { createHash } from "node:crypto";
import { UpstreamServiceError } from "@/lib/domain/errors";
import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  IngestionResult,
  SourceObjectRecord,
  SourceType,
} from "@/lib/domain/types";

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

interface BaseIngestionArgs {
  account: ConnectorAccountRecord;
  accessToken: string;
  workspaceId: string;
  fetcher: Fetcher;
}

interface SlackIngestionArgs extends BaseIngestionArgs {
  channelIds: string[];
}

interface GmailIngestionArgs extends BaseIngestionArgs {
  query: string;
}

function sha256Text(text: string): string {
  return `sha256:${createHash("sha256").update(text).digest("hex")}`;
}

async function readJson<T>(response: Response, source: SourceType, url: string): Promise<T> {
  const body = await response.text();
  if (response.status === 429) {
    const retryAfter = response.headers.get("retry-after") ?? "60";
    throw new UpstreamServiceError("Source API rate limit reached", {
      source,
      url,
      retryAfter,
      responseBody: body,
    });
  }
  if (!response.ok) {
    throw new UpstreamServiceError("Source API request failed", {
      source,
      url,
      status: response.status,
      responseBody: body,
    });
  }
  return JSON.parse(body) as T;
}

function objectId(source: string, externalId: string): string {
  return `obj_${source}_${sha256Text(externalId).slice(7, 19)}`;
}

function evidenceId(source: SourceType, externalId: string): string {
  return `ev_${source}_${sha256Text(externalId).slice(7, 19)}`;
}

function buildSourceObject(args: {
  sourceId: string;
  externalId: string;
  type: SourceObjectRecord["type"];
  url: string;
  title: string;
  author: string;
  createdAt: string;
  updatedAt: string;
  text: string;
  rawSnapshotUri: string | null;
}): SourceObjectRecord {
  return {
    id: objectId(args.sourceId, args.externalId),
    sourceId: args.sourceId,
    externalId: args.externalId,
    type: args.type,
    url: args.url,
    title: args.title,
    author: args.author,
    createdAt: args.createdAt,
    updatedAt: args.updatedAt,
    acl: ["support_team"],
    contentHash: sha256Text(args.text),
    rawSnapshotUri: args.rawSnapshotUri,
  };
}

function buildEvidence(args: {
  sourceObject: SourceObjectRecord;
  sourceType: SourceType;
  text: string;
}): EvidenceChunkRecord {
  return {
    id: evidenceId(args.sourceType, args.sourceObject.externalId),
    sourceObjectId: args.sourceObject.id,
    sourceType: args.sourceType,
    sourceUrl: args.sourceObject.url,
    title: args.sourceObject.title,
    author: args.sourceObject.author,
    text: args.text,
    capturedAt: new Date().toISOString(),
    acl: args.sourceObject.acl,
    status: "current",
  };
}

export async function ingestSlack(args: SlackIngestionArgs): Promise<IngestionResult> {
  const objects: SourceObjectRecord[] = [];
  const evidence: EvidenceChunkRecord[] = [];

  for (const channelId of args.channelIds) {
    const url = new URL("https://slack.com/api/conversations.history");
    url.searchParams.set("channel", channelId);
    url.searchParams.set("limit", "100");
    const response = await args.fetcher(url, {
      headers: { Authorization: `Bearer ${args.accessToken}` },
    });
    const body = await readJson<{
      ok: boolean;
      error?: string;
      messages?: Array<{ ts: string; text?: string; user?: string }>;
    }>(response, "slack", url.toString());
    if (!body.ok) {
      throw new UpstreamServiceError("Slack conversations.history returned ok=false", {
        source: "slack",
        error: body.error,
      });
    }
    for (const message of body.messages ?? []) {
      const text = message.text ?? "";
      const externalId = `${channelId}:${message.ts}`;
      const sourceObject = buildSourceObject({
        sourceId: "src_slack_support",
        externalId,
        type: "message",
        url: `https://slack.example/${channelId}/${message.ts}`,
        title: "Slack support message",
        author: message.user ?? "unknown",
        createdAt: new Date(Number(message.ts.split(".")[0]) * 1000).toISOString(),
        updatedAt: new Date(Number(message.ts.split(".")[0]) * 1000).toISOString(),
        text,
        rawSnapshotUri: `s3://skilllayer/raw/slack/${externalId}.json`,
      });
      objects.push(sourceObject);
      evidence.push(buildEvidence({ sourceObject, sourceType: "slack", text }));
    }
  }

  return { source: "slack", objects, evidence, rateLimitedUntil: null };
}

function notionTitle(page: { properties?: Record<string, unknown> }): string {
  const titleProperty = page.properties?.title as
    | { title?: Array<{ plain_text?: string }> }
    | undefined;
  return titleProperty?.title?.[0]?.plain_text ?? "Untitled Notion page";
}

function notionBlockText(block: Record<string, unknown>): string {
  const type = block.type as string | undefined;
  if (!type) {
    return "";
  }
  const typedBlock = block[type] as { rich_text?: Array<{ plain_text?: string }> } | undefined;
  return typedBlock?.rich_text?.map((item) => item.plain_text ?? "").join("") ?? "";
}

export async function ingestNotion(args: BaseIngestionArgs): Promise<IngestionResult> {
  const searchUrl = "https://api.notion.com/v1/search";
  const searchResponse = await args.fetcher(searchUrl, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${args.accessToken}`,
      "Content-Type": "application/json",
      "Notion-Version": "2026-03-11",
    },
    body: JSON.stringify({ filter: { value: "page", property: "object" }, page_size: 50 }),
  });
  const search = await readJson<{
    results: Array<{
      object: string;
      id: string;
      url?: string;
      properties?: Record<string, unknown>;
      last_edited_time?: string;
    }>;
  }>(searchResponse, "notion", searchUrl);

  const objects: SourceObjectRecord[] = [];
  const evidence: EvidenceChunkRecord[] = [];
  for (const page of search.results.filter((item) => item.object === "page")) {
    const blocksUrl = `https://api.notion.com/v1/blocks/${page.id}/children?page_size=100`;
    const blocksResponse = await args.fetcher(blocksUrl, {
      headers: {
        Authorization: `Bearer ${args.accessToken}`,
        "Notion-Version": "2026-03-11",
      },
    });
    const blocks = await readJson<{ results: Array<Record<string, unknown>> }>(
      blocksResponse,
      "notion",
      blocksUrl,
    );
    const text = blocks.results.map(notionBlockText).filter((item) => item.length > 0).join("\n");
    const sourceObject = buildSourceObject({
      sourceId: "src_notion_policies",
      externalId: page.id,
      type: "document",
      url: page.url ?? `https://notion.so/${page.id}`,
      title: notionTitle(page),
      author: args.account.externalAccountName,
      createdAt: page.last_edited_time ?? new Date().toISOString(),
      updatedAt: page.last_edited_time ?? new Date().toISOString(),
      text,
      rawSnapshotUri: `s3://skilllayer/raw/notion/${page.id}.json`,
    });
    objects.push(sourceObject);
    evidence.push(buildEvidence({ sourceObject, sourceType: "notion", text }));
  }

  return { source: "notion", objects, evidence, rateLimitedUntil: null };
}

export async function ingestGmail(args: GmailIngestionArgs): Promise<IngestionResult> {
  const listUrl = new URL("https://gmail.googleapis.com/gmail/v1/users/me/messages");
  listUrl.searchParams.set("q", args.query);
  listUrl.searchParams.set("maxResults", "50");
  const listResponse = await args.fetcher(listUrl, {
    headers: { Authorization: `Bearer ${args.accessToken}` },
  });
  const list = await readJson<{ messages?: Array<{ id: string; threadId: string }> }>(
    listResponse,
    "gmail",
    listUrl.toString(),
  );

  const objects: SourceObjectRecord[] = [];
  const evidence: EvidenceChunkRecord[] = [];
  for (const messageRef of list.messages ?? []) {
    const getUrl = `https://gmail.googleapis.com/gmail/v1/users/me/messages/${messageRef.id}?format=metadata`;
    const getResponse = await args.fetcher(getUrl, {
      headers: { Authorization: `Bearer ${args.accessToken}` },
    });
    const message = await readJson<{
      id: string;
      threadId: string;
      snippet?: string;
      payload?: { headers?: Array<{ name: string; value: string }> };
    }>(getResponse, "gmail", getUrl);
    const headers = message.payload?.headers ?? [];
    const subject = headers.find((item) => item.name.toLowerCase() === "subject")?.value ?? "Gmail message";
    const from = headers.find((item) => item.name.toLowerCase() === "from")?.value ?? "unknown";
    const text = message.snippet ?? "";
    const sourceObject = buildSourceObject({
      sourceId: "src_gmail_support",
      externalId: message.id,
      type: "email",
      url: `https://mail.google.com/mail/u/0/#inbox/${message.id}`,
      title: subject,
      author: from,
      createdAt: new Date().toISOString(),
      updatedAt: new Date().toISOString(),
      text,
      rawSnapshotUri: `s3://skilllayer/raw/gmail/${message.id}.json`,
    });
    objects.push(sourceObject);
    evidence.push(buildEvidence({ sourceObject, sourceType: "gmail", text }));
  }

  return { source: "gmail", objects, evidence, rateLimitedUntil: null };
}

export async function ingestLinear(args: BaseIngestionArgs): Promise<IngestionResult> {
  const url = "https://api.linear.app/graphql";
  const response = await args.fetcher(url, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${args.accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      query:
        "query SkillLayerIssues { issues(first: 50) { nodes { id identifier title description url createdAt updatedAt comments(first: 25) { nodes { id body } } } } }",
    }),
  });
  const body = await readJson<{
    data?: {
      issues?: {
        nodes?: Array<{
          id: string;
          identifier: string;
          title: string;
          description?: string;
          url: string;
          createdAt: string;
          updatedAt: string;
          comments?: { nodes?: Array<{ id: string; body: string }> };
        }>;
      };
    };
    errors?: unknown[];
  }>(response, "linear", url);
  if (body.errors && body.errors.length > 0) {
    throw new UpstreamServiceError("Linear GraphQL returned errors", {
      source: "linear",
      errors: body.errors,
    });
  }

  const objects: SourceObjectRecord[] = [];
  const evidence: EvidenceChunkRecord[] = [];
  for (const issue of body.data?.issues?.nodes ?? []) {
    const commentText = issue.comments?.nodes?.map((comment) => comment.body).join("\n") ?? "";
    const text = [issue.description ?? "", commentText].filter((item) => item.length > 0).join("\n");
    const sourceObject = buildSourceObject({
      sourceId: "src_linear_support",
      externalId: issue.id,
      type: "ticket",
      url: issue.url,
      title: issue.title,
      author: issue.identifier,
      createdAt: issue.createdAt,
      updatedAt: issue.updatedAt,
      text,
      rawSnapshotUri: `s3://skilllayer/raw/linear/${issue.id}.json`,
    });
    objects.push(sourceObject);
    evidence.push(buildEvidence({ sourceObject, sourceType: "linear", text }));
  }

  return { source: "linear", objects, evidence, rateLimitedUntil: null };
}
