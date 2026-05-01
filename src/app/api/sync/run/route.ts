import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { ValidationFailureError } from "@/lib/domain/errors";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import { runLinearSync } from "@/lib/sync/linear";
import { runNotionSync } from "@/lib/sync/notion";
import { runSlackSync } from "@/lib/sync/slack";
import type { SkillLayerRepository } from "@/lib/storage/repository";

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
type RunnableSyncSource = "slack" | "notion" | "linear";

interface SyncHandlerArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  linearPageSize: number;
  linearRetryCount: number;
  notionPageSize: number;
  notionRetryCount: number;
  now: () => Date;
  repository: SkillLayerRepository;
  sleep: (milliseconds: number) => Promise<void>;
  slackPageSize: number;
  slackRetryCount: number;
  workspaceId: string;
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

export async function POST(request: Request): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleSyncPOST(request, {
      authServiceUrl: config.authServiceUrl,
      encryptionKeyBase64: config.encryptionKeyBase64,
      fetcher: fetch,
      linearPageSize: config.linearPageSize,
      linearRetryCount: config.linearRetryCount,
      notionPageSize: config.notionPageSize,
      notionRetryCount: config.notionRetryCount,
      now: () => new Date(),
      repository: createOperationalRepository(config),
      sleep,
      slackPageSize: config.slackPageSize,
      slackRetryCount: config.slackRetryCount,
      workspaceId: config.workspaceId,
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

async function syncSourceFromRequest(request: Request): Promise<RunnableSyncSource> {
  const requestBody = await request.text();
  if (requestBody.trim().length === 0) {
    return "slack";
  }
  let body: { source?: unknown };
  try {
    body = JSON.parse(requestBody) as { source?: unknown };
  } catch (error) {
    throw new ValidationFailureError("Sync request body must be valid JSON", {
      error: error instanceof Error ? error.message : "Unknown JSON parse error",
    });
  }
  if (body.source === undefined) {
    return "slack";
  }
  if (body.source === "slack" || body.source === "notion" || body.source === "linear") {
    return body.source;
  }
  throw new ValidationFailureError("Unsupported sync source", {
    source: body.source,
  });
}

export async function handleSyncPOST(request: Request, args: SyncHandlerArgs): Promise<Response> {
  const source = await syncSourceFromRequest(request);
  if (source === "slack") {
    const job = await runSlackSync(args.repository, {
      authServiceUrl: args.authServiceUrl,
      encryptionKeyBase64: args.encryptionKeyBase64,
      fetcher: args.fetcher,
      now: args.now,
      pageSize: args.slackPageSize,
      retryCount: args.slackRetryCount,
      sleep: args.sleep,
      workspaceId: args.workspaceId,
    });
    return Response.json({ job });
  }
  if (source === "linear") {
    const job = await runLinearSync(args.repository, {
      authServiceUrl: args.authServiceUrl,
      encryptionKeyBase64: args.encryptionKeyBase64,
      fetcher: args.fetcher,
      now: args.now,
      pageSize: args.linearPageSize,
      retryCount: args.linearRetryCount,
      sleep: args.sleep,
      workspaceId: args.workspaceId,
    });
    return Response.json({ job });
  }
  const job = await runNotionSync(args.repository, {
    authServiceUrl: args.authServiceUrl,
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
    now: args.now,
    pageSize: args.notionPageSize,
    retryCount: args.notionRetryCount,
    sleep: args.sleep,
    workspaceId: args.workspaceId,
  });
  return Response.json({ job });
}
