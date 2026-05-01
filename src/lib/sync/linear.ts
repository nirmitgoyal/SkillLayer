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

interface RunLinearSyncArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  workspaceId: string;
}

interface LinearComment {
  id: string;
  body?: string | null;
}

interface LinearIssue {
  id: string;
  identifier: string;
  title: string;
  description?: string | null;
  url: string;
  createdAt: string;
  updatedAt: string;
  comments?: {
    nodes?: LinearComment[];
  };
}

interface LinearPageInfo {
  hasNextPage?: boolean;
  endCursor?: string | null;
}

interface LinearIssuesResponse {
  data?: {
    issues?: {
      nodes?: LinearIssue[];
      pageInfo?: LinearPageInfo;
    };
  };
  errors?: unknown[];
}

interface LinearIssuePage {
  issues: LinearIssue[];
  nextCursor: string | null;
}

interface LinearIssuesVariables {
  first: number;
  cursor: string | null;
}

const LINEAR_API_URL = "https://api.linear.app/graphql";
const LINEAR_ISSUES_QUERY = `
  query SkillLayerIssues($first: Int!, $cursor: String) {
    issues(first: $first, after: $cursor) {
      nodes {
        id
        identifier
        title
        description
        url
        createdAt
        updatedAt
        comments(first: 25) {
          nodes {
            id
            body
          }
        }
      }
      pageInfo {
        hasNextPage
        endCursor
      }
    }
  }
`;

function sha256Text(text: string): string {
  return createHash("sha256").update(text).digest("hex");
}

function sourceIdForAccount(account: ConnectorAccountRecord, workspaceId: string): string {
  return buildSourceRecordId({
    externalAccountId: account.externalAccountId,
    source: "linear",
    workspaceId,
  });
}

function objectId(sourceId: string, externalId: string): string {
  return `obj_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function evidenceId(sourceId: string, externalId: string): string {
  return `ev_${sourceId}_${sha256Text(externalId).slice(0, 12)}`;
}

function nextCursor(pageInfo: LinearPageInfo | undefined): string | null {
  const cursor = pageInfo?.endCursor?.trim();
  return pageInfo?.hasNextPage && cursor && cursor.length > 0 ? cursor : null;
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
  rateLimitedUntil: string;
  responseBody: string;
  retryAfterSecondsValue: number;
  url: string;
}): SourceRateLimitError {
  return new SourceRateLimitError("Linear API rate limit reached", {
    source: "linear",
    url: args.url,
    retryAfter: args.retryAfterSecondsValue,
    responseBody: args.responseBody,
    rateLimitedUntil: args.rateLimitedUntil,
  });
}

function syncFailureMessage(error: unknown): string {
  if (error instanceof Error && error.message.length > 0) {
    return `Linear sync failed: ${error.message}`;
  }
  return "Linear sync failed: Unknown error";
}

async function parseLinearJson(response: Response, url: string, now: Date): Promise<LinearIssuesResponse> {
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
    throw new UpstreamServiceError("Linear API returned a non-2xx response", {
      source: "linear",
      url,
      status: response.status,
      responseBody,
    });
  }
  let parsed: LinearIssuesResponse;
  try {
    parsed = JSON.parse(responseBody) as LinearIssuesResponse;
  } catch (error) {
    throw new UpstreamServiceError("Linear API returned invalid JSON", {
      source: "linear",
      url,
      responseBody,
      error: error instanceof Error ? error.message : "Unknown JSON parse error",
    });
  }
  if (Array.isArray(parsed.errors) && parsed.errors.length > 0) {
    throw new UpstreamServiceError("Linear GraphQL returned errors", {
      source: "linear",
      url,
      errors: parsed.errors,
    });
  }
  return parsed;
}

async function fetchLinearIssuesPage(args: {
  accessToken: string;
  fetcher: Fetcher;
  now: () => Date;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  variables: LinearIssuesVariables;
}): Promise<LinearIssuePage> {
  for (let attempt = 0; attempt <= args.retryCount; attempt += 1) {
    const now = args.now();
    try {
      const response = await args.fetcher(LINEAR_API_URL, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${args.accessToken}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          query: LINEAR_ISSUES_QUERY,
          variables: args.variables,
        }),
      });
      const parsed = await parseLinearJson(response, LINEAR_API_URL, now);
      const issues = parsed.data?.issues;
      return {
        issues: issues?.nodes ?? [],
        nextCursor: nextCursor(issues?.pageInfo),
      };
    } catch (error) {
      if (error instanceof SourceRateLimitError && attempt < args.retryCount) {
        console.warn("linear_api_rate_limited", {
          attempt,
          retryCount: args.retryCount,
          retryAfter: error.context.retryAfter,
          url: LINEAR_API_URL,
        });
        await args.sleep(Number(error.context.retryAfter) * 1000);
        continue;
      }
      throw error;
    }
  }
  throw new UpstreamServiceError("Linear API retry loop exited unexpectedly", {
    source: "linear",
    url: LINEAR_API_URL,
  });
}

async function listVisibleIssues(args: {
  accessToken: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
}): Promise<LinearIssue[]> {
  const issues: LinearIssue[] = [];
  let cursor: string | null = null;
  do {
    const page = await fetchLinearIssuesPage({
      accessToken: args.accessToken,
      fetcher: args.fetcher,
      now: args.now,
      retryCount: args.retryCount,
      sleep: args.sleep,
      variables: {
        first: args.pageSize,
        cursor,
      },
    });
    issues.push(...page.issues);
    cursor = page.nextCursor;
  } while (cursor);
  return issues;
}

function issueText(issue: LinearIssue): string {
  const comments = issue.comments?.nodes ?? [];
  return [
    issue.description ?? "",
    ...comments.map((comment) => comment.body ?? ""),
  ]
    .map((item) => item.trim())
    .filter((item) => item.length > 0)
    .join("\n");
}

function buildSourceObject(args: {
  account: ConnectorAccountRecord;
  issue: LinearIssue;
  sourceId: string;
  text: string;
}): SourceObjectRecord {
  const sourceAcl = [`linear:${args.account.externalAccountId}`];
  return {
    id: objectId(args.sourceId, args.issue.id),
    sourceId: args.sourceId,
    externalId: args.issue.id,
    type: "ticket",
    url: args.issue.url,
    title: args.issue.title,
    author: args.issue.identifier,
    createdAt: args.issue.createdAt,
    updatedAt: args.issue.updatedAt,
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
    sourceType: "linear",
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
    type: "linear",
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

async function activeLinearAccount(
  repository: SkillLayerRepository,
  args: RunLinearSyncArgs,
): Promise<ConnectorAccountRecord> {
  const account = await repository.getConnectorAccount("linear");
  if (!account) {
    throw new ValidationFailureError("Linear connector account must exist before sync", {
      source: "linear",
    });
  }
  if (!isExpired(account, args.now())) {
    return account;
  }
  return refreshStoredConnectorAccount(repository, {
    authServiceUrl: args.authServiceUrl,
    source: "linear",
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
  });
}

export async function runLinearSync(
  repository: SkillLayerRepository,
  args: RunLinearSyncArgs,
): Promise<SyncJobRecord> {
  const startedAt = args.now().toISOString();
  const account = await activeLinearAccount(repository, args);
  const sourceId = sourceIdForAccount(account, args.workspaceId);
  const previousLastSyncAt = await sourceLastSyncAt(repository, sourceId);
  const startedJob: SyncJobRecord = {
    id: buildSyncJobId({
      source: "linear",
      startedAt,
      workspaceId: args.workspaceId,
    }),
    sourceId,
    status: "started",
    startedAt,
    completedAt: null,
    objectsIndexed: 0,
    message: "Linear sync started.",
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
    const issues = await listVisibleIssues({
      accessToken,
      fetcher: args.fetcher,
      now: args.now,
      pageSize: args.pageSize,
      retryCount: args.retryCount,
      sleep: args.sleep,
    });
    let indexedCount = 0;
    for (const issue of issues) {
      const text = issueText(issue);
      if (text.length === 0) {
        continue;
      }
      const capturedAt = args.now().toISOString();
      const sourceObject = buildSourceObject({
        account,
        issue,
        sourceId,
        text,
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
      message: `Linear sync complete. Indexed ${indexedCount} tickets.`,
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
        message: `Linear rate limited until ${rateLimitedUntil}.`,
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
