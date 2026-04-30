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

interface RunSlackSyncArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  workspaceId: string;
}

interface SlackConversation {
  id: string;
  name?: string;
  is_channel?: boolean;
  is_group?: boolean;
  is_im?: boolean;
  is_mpim?: boolean;
}

interface SlackMessage {
  type?: string;
  ts: string;
  text?: string;
  user?: string;
  username?: string;
  bot_id?: string;
}

interface SlackListResponse {
  ok: boolean;
  error?: string;
  needed?: string;
  channels?: SlackConversation[];
  response_metadata?: {
    next_cursor?: string;
  };
}

interface SlackHistoryResponse {
  ok: boolean;
  error?: string;
  needed?: string;
  messages?: SlackMessage[];
  response_metadata?: {
    next_cursor?: string;
  };
}

const SLACK_CONVERSATION_TYPES = "public_channel,private_channel,mpim,im";

function sha256Text(text: string): string {
  return createHash("sha256").update(text).digest("hex");
}

function sourceIdForAccount(account: ConnectorAccountRecord, workspaceId: string): string {
  return buildSourceRecordId({
    externalAccountId: account.externalAccountId,
    source: "slack",
    workspaceId,
  });
}

function objectId(sourceId: string, externalId: string): string {
  return `obj_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function evidenceId(sourceId: string, externalId: string): string {
  return `ev_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function nextCursor(responseMetadata: { next_cursor?: string } | undefined): string | null {
  const cursor = responseMetadata?.next_cursor?.trim();
  return cursor && cursor.length > 0 ? cursor : null;
}

function retryAfterSeconds(response: Response): number {
  const value = response.headers.get("Retry-After") ?? "60";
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
  return new SourceRateLimitError("Slack API rate limit reached", {
    source: "slack",
    url: args.url,
    retryAfter: args.retryAfterSecondsValue,
    responseBody: args.responseBody,
    rateLimitedUntil: args.rateLimitedUntil,
  });
}

function syncFailureMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return `Slack sync failed: ${error.message}`;
  }
  return "Slack sync failed: Unknown error";
}

async function parseSlackJson<T>(response: Response, url: string, now: Date): Promise<T> {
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
    throw new UpstreamServiceError("Slack API returned a non-2xx response", {
      source: "slack",
      url,
      status: response.status,
      responseBody,
    });
  }
  try {
    return JSON.parse(responseBody) as T;
  } catch (error) {
    throw new UpstreamServiceError("Slack API returned invalid JSON", {
      source: "slack",
      url,
      responseBody,
      error: error instanceof Error ? error.message : "Unknown JSON parse error",
    });
  }
}

function assertSlackOk(
  response: SlackListResponse | SlackHistoryResponse,
  url: string,
): void {
  if (!response.ok) {
    throw new UpstreamServiceError("Slack API returned ok=false", {
      source: "slack",
      url,
      slackError: response.error,
      needed: response.needed,
    });
  }
}

async function fetchSlackJson<T extends SlackListResponse | SlackHistoryResponse>(args: {
  fetcher: Fetcher;
  url: URL;
  accessToken: string;
  retryCount: number;
  now: () => Date;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<T> {
  for (let attempt = 0; attempt <= args.retryCount; attempt += 1) {
    const now = args.now();
    try {
      const response = await args.fetcher(args.url, {
        headers: { Authorization: `Bearer ${args.accessToken}` },
      });
      const parsed = await parseSlackJson<T>(response, args.url.toString(), now);
      assertSlackOk(parsed, args.url.toString());
      return parsed;
    } catch (error) {
      if (error instanceof SourceRateLimitError && attempt < args.retryCount) {
        console.warn("slack_api_rate_limited", {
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
  throw new UpstreamServiceError("Slack API retry loop exited unexpectedly", {
    source: "slack",
    url: args.url.toString(),
  });
}

async function listVisibleConversations(args: {
  accessToken: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<SlackConversation[]> {
  const conversations: SlackConversation[] = [];
  let cursor: string | null = null;
  do {
    const url = new URL("https://slack.com/api/conversations.list");
    url.searchParams.set("types", SLACK_CONVERSATION_TYPES);
    url.searchParams.set("exclude_archived", "true");
    url.searchParams.set("limit", String(args.pageSize));
    if (cursor) {
      url.searchParams.set("cursor", cursor);
    }
    const response = await fetchSlackJson<SlackListResponse>({
      fetcher: args.fetcher,
      url,
      accessToken: args.accessToken,
      retryCount: args.retryCount,
      now: args.now,
      sleep: args.sleep,
    });
    conversations.push(...(response.channels ?? []));
    cursor = nextCursor(response.response_metadata);
  } while (cursor);
  return conversations;
}

async function listConversationMessages(args: {
  accessToken: string;
  channelId: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<SlackMessage[]> {
  const messages: SlackMessage[] = [];
  let cursor: string | null = null;
  do {
    const url = new URL("https://slack.com/api/conversations.history");
    url.searchParams.set("channel", args.channelId);
    url.searchParams.set("limit", String(args.pageSize));
    if (cursor) {
      url.searchParams.set("cursor", cursor);
    }
    const response = await fetchSlackJson<SlackHistoryResponse>({
      fetcher: args.fetcher,
      url,
      accessToken: args.accessToken,
      retryCount: args.retryCount,
      now: args.now,
      sleep: args.sleep,
    });
    messages.push(...(response.messages ?? []));
    cursor = nextCursor(response.response_metadata);
  } while (cursor);
  return messages;
}

function conversationName(conversation: SlackConversation): string {
  if (conversation.name && conversation.name.length > 0) {
    return conversation.name;
  }
  if (conversation.is_im) {
    return "direct-message";
  }
  if (conversation.is_mpim) {
    return "group-message";
  }
  return conversation.id;
}

function messageAuthor(message: SlackMessage): string {
  return message.user ?? message.username ?? message.bot_id ?? "unknown";
}

function isoFromSlackTimestamp(ts: string): string {
  const seconds = Number(ts.split(".")[0]);
  if (!Number.isFinite(seconds)) {
    throw new UpstreamServiceError("Slack message timestamp is invalid", {
      source: "slack",
      ts,
    });
  }
  return new Date(seconds * 1000).toISOString();
}

function buildSourceObject(args: {
  account: ConnectorAccountRecord;
  conversation: SlackConversation;
  message: SlackMessage;
  sourceId: string;
  text: string;
}): SourceObjectRecord {
  const externalId = `${args.conversation.id}:${args.message.ts}`;
  const createdAt = isoFromSlackTimestamp(args.message.ts);
  const sourceAcl = [`slack:${args.account.externalAccountId}`];
  return {
    id: objectId(args.sourceId, externalId),
    sourceId: args.sourceId,
    externalId,
    type: "message",
    url: `https://slack.com/archives/${args.conversation.id}/p${args.message.ts.replace(".", "")}`,
    title: `Slack ${conversationName(args.conversation)} message`,
    author: messageAuthor(args.message),
    createdAt,
    updatedAt: createdAt,
    acl: sourceAcl,
    contentHash: `sha256:${sha256Text(args.text)}`,
    rawSnapshotUri: `s3://skilllayer/raw/slack/${args.account.externalAccountId}/${externalId}.json`,
  };
}

function buildEvidence(args: {
  sourceObject: SourceObjectRecord;
  sourceId: string;
  text: string;
  capturedAt: string;
}): EvidenceChunkRecord {
  return {
    id: evidenceId(args.sourceId, args.sourceObject.externalId),
    sourceObjectId: args.sourceObject.id,
    sourceType: "slack",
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
    type: "slack",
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

async function activeSlackAccount(
  repository: SkillLayerRepository,
  args: RunSlackSyncArgs,
): Promise<ConnectorAccountRecord> {
  const account = await repository.getConnectorAccount("slack");
  if (!account) {
    throw new ValidationFailureError("Slack connector account must exist before sync", {
      source: "slack",
    });
  }
  if (!isExpired(account, args.now())) {
    return account;
  }
  return refreshStoredConnectorAccount(repository, {
    authServiceUrl: args.authServiceUrl,
    source: "slack",
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
  });
}

export async function runSlackSync(
  repository: SkillLayerRepository,
  args: RunSlackSyncArgs,
): Promise<SyncJobRecord> {
  const startedAt = args.now().toISOString();
  const account = await activeSlackAccount(repository, args);
  const sourceId = sourceIdForAccount(account, args.workspaceId);
  const previousLastSyncAt = await sourceLastSyncAt(repository, sourceId);
  const startedJob: SyncJobRecord = {
    id: buildSyncJobId({
      source: "slack",
      startedAt,
      workspaceId: args.workspaceId,
    }),
    sourceId,
    status: "started",
    startedAt,
    completedAt: null,
    objectsIndexed: 0,
    message: "Slack sync started.",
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
    const conversations = await listVisibleConversations({
      accessToken,
      fetcher: args.fetcher,
      now: args.now,
      pageSize: args.pageSize,
      retryCount: args.retryCount,
      sleep: args.sleep,
    });
    const completedSourceAccount = {
      ...account,
      scopes:
        conversations.length > 0
          ? conversations.map((conversation) => conversationName(conversation))
          : account.scopes,
    };
    let indexedCount = 0;
    for (const conversation of conversations) {
      const messages = await listConversationMessages({
        accessToken,
        channelId: conversation.id,
        fetcher: args.fetcher,
        now: args.now,
        pageSize: args.pageSize,
        retryCount: args.retryCount,
        sleep: args.sleep,
      });
      for (const message of messages) {
        const text = (message.text ?? "").trim();
        if (text.length === 0) {
          continue;
        }
        const sourceObject = buildSourceObject({
          account,
          conversation,
          message,
          sourceId,
          text,
        });
        await repository.saveSourceObject(sourceObject);
        await repository.saveEvidenceChunk(
          buildEvidence({
            sourceObject,
            sourceId,
            text,
            capturedAt: args.now().toISOString(),
          }),
        );
        indexedCount += 1;
      }
    }
    const objectCount = await repository.countSourceObjects(sourceId);
    const completedAt = args.now().toISOString();
    await repository.saveSourceRecord(
      buildSource({
        account: completedSourceAccount,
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
      message: `Slack sync complete. Indexed ${indexedCount} messages.`,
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
        message: `Slack rate limited until ${rateLimitedUntil}.`,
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
