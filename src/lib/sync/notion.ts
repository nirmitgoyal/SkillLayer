import { createHash } from "node:crypto";
import { refreshStoredConnectorAccount } from "@/lib/connectors/auth-service";
import { decryptConnectorToken } from "@/lib/connectors/tokens";
import { SourceRateLimitError, UpstreamServiceError, ValidationFailureError } from "@/lib/domain/errors";
import type {
  ConnectorAccountRecord,
  EvidenceChunkRecord,
  SourceObjectRecord,
  SourceRecord,
  SyncJobRecord,
} from "@/lib/domain/types";
import { buildSourceRecordId, buildSyncJobId } from "@/lib/runtime/workspace-ids";
import type { SkillLayerRepository } from "@/lib/storage/repository";

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

interface RunNotionSyncArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  workspaceId: string;
}

interface NotionSearchPage {
  object: string;
  id: string;
  url?: string;
  properties?: Record<string, unknown>;
  created_time?: string;
  last_edited_time?: string;
}

interface NotionSearchResponse {
  results: NotionSearchPage[];
  has_more?: boolean;
  next_cursor?: string | null;
}

interface NotionBlock {
  id?: string;
  type?: string;
  has_children?: boolean;
  [key: string]: unknown;
}

interface NotionBlocksResponse {
  results: NotionBlock[];
  has_more?: boolean;
  next_cursor?: string | null;
}

interface NotionRichText {
  plain_text?: string;
}

function sha256Text(text: string): string {
  return createHash("sha256").update(text).digest("hex");
}

function sourceIdForAccount(account: ConnectorAccountRecord, workspaceId: string): string {
  return buildSourceRecordId({
    externalAccountId: account.externalAccountId,
    source: "notion",
    workspaceId,
  });
}

function objectId(sourceId: string, externalId: string): string {
  return `obj_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function evidenceId(sourceId: string, externalId: string): string {
  return `ev_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function nextCursor(hasMore: boolean | undefined, cursor: string | null | undefined): string | null {
  const next = cursor?.trim();
  return hasMore && next && next.length > 0 ? next : null;
}

function retryAfterSeconds(response: Response): number {
  const value = response.headers.get("Retry-After") ?? response.headers.get("retry-after") ?? "60";
  const seconds = Number(value);
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return 60;
  }
  return seconds;
}

function sourceRateLimitError(args: {
  url: string;
  retryAfterSecondsValue: number;
  responseBody: string;
  rateLimitedUntil: string;
}): SourceRateLimitError {
  return new SourceRateLimitError("Notion API rate limit reached", {
    source: "notion",
    url: args.url,
    retryAfter: args.retryAfterSecondsValue,
    responseBody: args.responseBody,
    rateLimitedUntil: args.rateLimitedUntil,
  });
}

function syncFailureMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return `Notion sync failed: ${error.message}`;
  }
  return "Notion sync failed: Unknown error";
}

async function parseNotionJson<T>(response: Response, url: string, now: Date): Promise<T> {
  const responseBody = await response.text();
  if (response.status === 429) {
    const retryAfterSecondsValue = retryAfterSeconds(response);
    throw sourceRateLimitError({
      url,
      retryAfterSecondsValue,
      responseBody,
      rateLimitedUntil: new Date(now.getTime() + retryAfterSecondsValue * 1000).toISOString(),
    });
  }
  if (!response.ok) {
    throw new UpstreamServiceError("Notion API returned a non-2xx response", {
      source: "notion",
      url,
      status: response.status,
      responseBody,
    });
  }
  try {
    return JSON.parse(responseBody) as T;
  } catch (error) {
    throw new UpstreamServiceError("Notion API returned invalid JSON", {
      source: "notion",
      url,
      responseBody,
      error: error instanceof Error ? error.message : "Unknown JSON parse error",
    });
  }
}

async function fetchNotionJson<T>(args: {
  accessToken: string;
  fetcher: Fetcher;
  init: RequestInit;
  now: () => Date;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  url: URL;
}): Promise<T> {
  for (let attempt = 0; attempt <= args.retryCount; attempt += 1) {
    const now = args.now();
    try {
      const headers = new Headers(args.init.headers);
      headers.set("Authorization", `Bearer ${args.accessToken}`);
      headers.set("Notion-Version", "2026-03-11");
      const response = await args.fetcher(args.url, {
        ...args.init,
        headers,
      });
      return await parseNotionJson<T>(response, args.url.toString(), now);
    } catch (error) {
      if (error instanceof SourceRateLimitError && attempt < args.retryCount) {
        console.warn("notion_api_rate_limited", {
          attempt,
          retryCount: args.retryCount,
          retryAfter: error.context.retryAfter,
          url: args.url.toString(),
        });
        await args.sleep(Number(error.context.retryAfter) * 1000);
        continue;
      }
      throw error;
    }
  }
  throw new UpstreamServiceError("Notion API retry loop exited unexpectedly", {
    source: "notion",
  });
}

async function searchNotionPages(args: {
  accessToken: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<NotionSearchPage[]> {
  const pages: NotionSearchPage[] = [];
  let cursor: string | null = null;
  do {
    const body: Record<string, unknown> = {
      filter: { value: "page", property: "object" },
      page_size: args.pageSize,
    };
    if (cursor) {
      body.start_cursor = cursor;
    }
    const response = await fetchNotionJson<NotionSearchResponse>({
      accessToken: args.accessToken,
      fetcher: args.fetcher,
      init: {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      },
      now: args.now,
      retryCount: args.retryCount,
      sleep: args.sleep,
      url: new URL("https://api.notion.com/v1/search"),
    });
    pages.push(...response.results.filter((item) => item.object === "page"));
    cursor = nextCursor(response.has_more, response.next_cursor);
  } while (cursor);
  return pages;
}

async function listBlockChildren(args: {
  accessToken: string;
  blockId: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<NotionBlock[]> {
  const blocks: NotionBlock[] = [];
  let cursor: string | null = null;
  do {
    const url = new URL(`https://api.notion.com/v1/blocks/${args.blockId}/children`);
    url.searchParams.set("page_size", String(args.pageSize));
    if (cursor) {
      url.searchParams.set("start_cursor", cursor);
    }
    const response = await fetchNotionJson<NotionBlocksResponse>({
      accessToken: args.accessToken,
      fetcher: args.fetcher,
      init: { method: "GET" },
      now: args.now,
      retryCount: args.retryCount,
      sleep: args.sleep,
      url,
    });
    for (const block of response.results) {
      blocks.push(block);
      if (block.has_children && block.id) {
        blocks.push(
          ...(await listBlockChildren({
            accessToken: args.accessToken,
            blockId: block.id,
            fetcher: args.fetcher,
            now: args.now,
            pageSize: args.pageSize,
            retryCount: args.retryCount,
            sleep: args.sleep,
          })),
        );
      }
    }
    cursor = nextCursor(response.has_more, response.next_cursor);
  } while (cursor);
  return blocks;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function richTextPlainText(value: unknown): string {
  if (!Array.isArray(value)) {
    return "";
  }
  return value
    .map((item: unknown) => (isRecord(item) ? (item as NotionRichText).plain_text ?? "" : ""))
    .join("");
}

function notionTitle(page: NotionSearchPage): string {
  const properties = page.properties ?? {};
  for (const property of Object.values(properties)) {
    if (!isRecord(property)) {
      continue;
    }
    const type = typeof property.type === "string" ? property.type : null;
    if (type === "title") {
      const title = richTextPlainText(property.title).trim();
      if (title.length > 0) {
        return title;
      }
    }
  }
  return "Untitled Notion page";
}

function notionBlockText(block: NotionBlock): string {
  const type = block.type;
  if (!type) {
    return "";
  }
  const typedBlock = block[type];
  if (!isRecord(typedBlock)) {
    return "";
  }
  const richText = richTextPlainText(typedBlock.rich_text).trim();
  if (richText.length > 0) {
    return richText;
  }
  const title = typeof typedBlock.title === "string" ? typedBlock.title.trim() : "";
  return title;
}

function buildSourceObject(args: {
  account: ConnectorAccountRecord;
  fallbackTimestamp: string;
  page: NotionSearchPage;
  sourceId: string;
  text: string;
  title: string;
}): SourceObjectRecord {
  const createdAt = args.page.created_time ?? args.page.last_edited_time ?? args.fallbackTimestamp;
  const updatedAt = args.page.last_edited_time ?? createdAt;
  const sourceAcl = [`notion:${args.account.externalAccountId}`];
  return {
    id: objectId(args.sourceId, args.page.id),
    sourceId: args.sourceId,
    externalId: args.page.id,
    type: "document",
    url: args.page.url ?? `https://notion.so/${args.page.id}`,
    title: args.title,
    author: args.account.externalAccountName,
    createdAt,
    updatedAt,
    acl: sourceAcl,
    contentHash: `sha256:${sha256Text(args.text)}`,
  };
}

function buildEvidence(args: {
  capturedAt: string;
  sourceId: string;
  sourceObject: SourceObjectRecord;
  text: string;
}): EvidenceChunkRecord {
  return {
    id: evidenceId(args.sourceId, args.sourceObject.externalId),
    sourceObjectId: args.sourceObject.id,
    sourceType: "notion",
    sourceUrl: args.sourceObject.url,
    title: args.sourceObject.title,
    author: args.sourceObject.author,
    text: args.text,
    capturedAt: args.capturedAt,
    acl: args.sourceObject.acl,
    status: "current",
  };
}

function buildSource(args: {
  account: ConnectorAccountRecord;
  objectCount: number;
  rateLimitedUntil: string | null;
  sourceId: string;
  status: SourceRecord["status"];
  syncedAt: string | null;
}): SourceRecord {
  return {
    id: args.sourceId,
    type: "notion",
    displayName: args.account.externalAccountName,
    status: args.status,
    scope: args.account.scopes,
    objectCount: args.objectCount,
    permissionsMode: "source_acl",
    lastSyncAt: args.syncedAt,
    rateLimitedUntil: args.rateLimitedUntil,
  };
}

function isExpired(account: ConnectorAccountRecord, now: Date): boolean {
  return new Date(account.expiresAt).getTime() <= now.getTime();
}

async function sourceLastSyncAt(
  repository: SkillLayerRepository,
  sourceId: string,
): Promise<string | null> {
  const sources = await repository.listSources();
  const source = sources.find((item) => item.id === sourceId);
  return source?.lastSyncAt ?? null;
}

async function activeNotionAccount(
  repository: SkillLayerRepository,
  args: RunNotionSyncArgs,
): Promise<ConnectorAccountRecord> {
  const account = await repository.getConnectorAccount("notion");
  if (!account) {
    throw new ValidationFailureError("Notion connector account must exist before sync", {
      source: "notion",
    });
  }
  if (!isExpired(account, args.now())) {
    return account;
  }
  return refreshStoredConnectorAccount(repository, {
    authServiceUrl: args.authServiceUrl,
    source: "notion",
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
  });
}

export async function runNotionSync(
  repository: SkillLayerRepository,
  args: RunNotionSyncArgs,
): Promise<SyncJobRecord> {
  const startedAt = args.now().toISOString();
  const account = await activeNotionAccount(repository, args);
  const sourceId = sourceIdForAccount(account, args.workspaceId);
  const previousLastSyncAt = await sourceLastSyncAt(repository, sourceId);
  const startedJob: SyncJobRecord = {
    id: buildSyncJobId({
      source: "notion",
      startedAt,
      workspaceId: args.workspaceId,
    }),
    sourceId,
    status: "started",
    startedAt,
    completedAt: null,
    objectsIndexed: 0,
    message: "Notion sync started.",
  };
  await repository.saveSourceRecord(
    buildSource({
      account,
      objectCount: await repository.countSourceObjects(sourceId),
      rateLimitedUntil: null,
      sourceId,
      status: "syncing",
      syncedAt: previousLastSyncAt,
    }),
  );
  await repository.saveSyncJob(startedJob);

  try {
    const accessToken = decryptConnectorToken(account.encryptedAccessToken, args.encryptionKeyBase64);
    const pages = await searchNotionPages({
      accessToken,
      fetcher: args.fetcher,
      now: args.now,
      pageSize: args.pageSize,
      retryCount: args.retryCount,
      sleep: args.sleep,
    });
    let indexedCount = 0;
    for (const page of pages) {
      const blocks = await listBlockChildren({
        accessToken,
        blockId: page.id,
        fetcher: args.fetcher,
        now: args.now,
        pageSize: args.pageSize,
        retryCount: args.retryCount,
        sleep: args.sleep,
      });
      const text = blocks
        .map(notionBlockText)
        .filter((item) => item.length > 0)
        .join("\n")
        .trim();
      if (text.length === 0) {
        continue;
      }
      const title = notionTitle(page);
      const capturedAt = args.now().toISOString();
      const sourceObject = buildSourceObject({
        account,
        fallbackTimestamp: capturedAt,
        page,
        sourceId,
        text,
        title,
      });
      await repository.saveSourceObject(sourceObject);
      await repository.saveEvidenceChunk(
        buildEvidence({
          capturedAt,
          sourceId,
          sourceObject,
          text,
        }),
      );
      indexedCount += 1;
    }
    const objectCount = await repository.countSourceObjects(sourceId);
    const completedAt = args.now().toISOString();
    await repository.saveSourceRecord(
      buildSource({
        account,
        objectCount,
        rateLimitedUntil: null,
        sourceId,
        status: "connected",
        syncedAt: completedAt,
      }),
    );
    return repository.saveSyncJob({
      ...startedJob,
      status: "completed",
      completedAt,
      objectsIndexed: indexedCount,
      message: `Notion sync complete. Indexed ${indexedCount} pages.`,
    });
  } catch (error) {
    if (error instanceof SourceRateLimitError) {
      const objectCount = await repository.countSourceObjects(sourceId);
      const rateLimitedUntil = String(error.context.rateLimitedUntil);
      await repository.saveSourceRecord(
        buildSource({
          account,
          objectCount,
          rateLimitedUntil,
          sourceId,
          status: "paused",
          syncedAt: previousLastSyncAt,
        }),
      );
      await repository.saveSyncJob({
        ...startedJob,
        status: "paused",
        completedAt: args.now().toISOString(),
        objectsIndexed: 0,
        message: `Notion rate limited until ${rateLimitedUntil}.`,
      });
      throw error;
    }
    const objectCount = await repository.countSourceObjects(sourceId);
    await repository.saveSourceRecord(
      buildSource({
        account,
        objectCount,
        rateLimitedUntil: null,
        sourceId,
        status: "error",
        syncedAt: previousLastSyncAt,
      }),
    );
    await repository.saveSyncJob({
      ...startedJob,
      status: "error",
      completedAt: args.now().toISOString(),
      objectsIndexed: 0,
      message: syncFailureMessage(error),
    });
    throw error;
  }
}
