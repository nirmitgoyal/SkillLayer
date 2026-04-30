import { buildConnectorStartUrl } from "@/lib/connectors/oauth";
import { assertSupportedSource } from "@/lib/runtime/demo-state";

interface RouteContext {
  params: Promise<{
    source: string;
  }>;
}

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  const params = await context.params;
  const source = assertSupportedSource(params.source);
  const body = (await request.json()) as { state?: string; sessionId?: string };
  const state = body.state ?? `state_${source}_demo`;
  const sessionId = body.sessionId ?? `session_${source}_demo`;
  const authorizationUrl = buildConnectorStartUrl({
    authBaseUrl: process.env.CONNECTOR_AUTH_BASE_URL ?? "https://auth.tracesearch.tech",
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
