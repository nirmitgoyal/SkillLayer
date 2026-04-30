import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import { runSlackSync } from "@/lib/sync/slack";
import type { SkillLayerRepository } from "@/lib/storage/repository";

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

interface SyncHandlerArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  now: () => Date;
  pageSize: number;
  repository: SkillLayerRepository;
  retryCount: number;
  sleep: (milliseconds: number) => Promise<void>;
  workspaceId: string;
}

function sleep(milliseconds: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, milliseconds);
  });
}

export async function POST(request: Request): Promise<Response> {
  try {
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleSyncPOST(request, {
      authServiceUrl: config.authServiceUrl,
      encryptionKeyBase64: config.encryptionKeyBase64,
      fetcher: fetch,
      now: () => new Date(),
      pageSize: config.slackPageSize,
      repository: createOperationalRepository(config),
      retryCount: config.slackRetryCount,
      sleep,
      workspaceId: config.workspaceId,
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleSyncPOST(_request: Request, args: SyncHandlerArgs): Promise<Response> {
  const job = await runSlackSync(args.repository, {
    authServiceUrl: args.authServiceUrl,
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
    now: args.now,
    pageSize: args.pageSize,
    retryCount: args.retryCount,
    sleep: args.sleep,
    workspaceId: args.workspaceId,
  });
  return Response.json({ job });
}
