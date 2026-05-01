import {
  ConnectorClaimNotReadyError,
  claimConnectorAccount,
} from "@/lib/connectors/auth-service";
import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { ValidationFailureError } from "@/lib/domain/errors";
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

interface ConnectorClaimHandlerArgs {
  authServiceUrl: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
  repository: SkillLayerRepository;
  workspaceId: string;
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadOperationalRuntimeConfig(process.env);
    return await handleConnectorClaimPOST(request, context, {
      authServiceUrl: config.authServiceUrl,
      encryptionKeyBase64: config.encryptionKeyBase64,
      fetcher: fetch,
      repository: createOperationalRepository(config),
      workspaceId: config.workspaceId,
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleConnectorClaimPOST(
  request: Request,
  context: RouteContext,
  args: ConnectorClaimHandlerArgs,
): Promise<Response> {
  const params = await context.params;
  const source = assertSupportedSource(params.source);
  const body = (await request.json()) as { state?: string; sessionId?: string };
  if (!body.state || !body.sessionId) {
    throw new ValidationFailureError("Connector claim requires state and sessionId", {
      source,
    });
  }
  try {
    const account = await claimConnectorAccount(args.repository, {
      authServiceUrl: args.authServiceUrl,
      source,
      state: body.state,
      sessionId: body.sessionId,
      workspaceId: args.workspaceId,
      encryptionKeyBase64: args.encryptionKeyBase64,
      fetcher: args.fetcher,
    });
    return Response.json({ account, ready: true });
  } catch (error) {
    if (error instanceof ConnectorClaimNotReadyError) {
      return Response.json({ ready: false, source }, { status: 202 });
    }
    throw error;
  }
}
