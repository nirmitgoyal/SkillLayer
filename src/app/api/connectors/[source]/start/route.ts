import { randomUUID } from "node:crypto";
import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { buildConnectorAuthStartUrl } from "@/lib/connectors/auth-service";
import { loadConnectorAuthRuntimeConfig } from "@/lib/runtime/config";
import { assertSupportedSource } from "@/lib/runtime/demo-state";
import { errorToResponse } from "@/lib/runtime/http";

interface RouteContext {
  params: Promise<{
    source: string;
  }>;
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  try {
    const authResponse = await rejectUnauthorizedApiRequest(request);
    if (authResponse) {
      return authResponse;
    }
    const config = loadConnectorAuthRuntimeConfig(process.env);
    return await handleConnectorStartPOST(request, context, {
      authServiceUrl: config.authServiceUrl,
    });
  } catch (error) {
    return errorToResponse(error);
  }
}

export async function handleConnectorStartPOST(
  _request: Request,
  context: RouteContext,
  args: { authServiceUrl: string },
): Promise<Response> {
  const params = await context.params;
  const source = assertSupportedSource(params.source);
  const state = `state_${source}_${randomUUID()}`;
  const sessionId = `session_${source}_${randomUUID()}`;
  const authorizationUrl = buildConnectorAuthStartUrl({
    authServiceUrl: args.authServiceUrl,
    source,
    state,
    sessionId,
  });
  return Response.json({
    source,
    state,
    sessionId,
    authorizationUrl: authorizationUrl.toString(),
  });
}
