import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { refreshStoredConnectorAccount } from "@/lib/connectors/auth-service";
import { loadOperationalRuntimeConfig } from "@/lib/runtime/config";
import { assertSupportedSource } from "@/lib/runtime/demo-state";
import { errorToResponse } from "@/lib/runtime/http";
import { createOperationalRepository } from "@/lib/runtime/repository";
import type { SkillLayerRepository } from "@/lib/storage/repository";

interface RouteContext {
  params: Promise<{
    source: string;
  }>;
}

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

interface ConnectorRefreshHandlerArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  repository: SkillLayerRepository;
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleConnectorRefreshPOST(request, context, {
      authServiceUrl: config.authServiceUrl,
      encryptionKeyBase64: config.encryptionKeyBase64,
      fetcher: fetch,
      repository: createOperationalRepository(config),
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleConnectorRefreshPOST(
  _request: Request,
  context: RouteContext,
  args: ConnectorRefreshHandlerArgs,
): Promise<Response> {
  const params = await context.params;
  const source = assertSupportedSource(params.source);
  const account = await refreshStoredConnectorAccount(args.repository, {
    authServiceUrl: args.authServiceUrl,
    source,
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
  });
  return Response.json({ account });
}
