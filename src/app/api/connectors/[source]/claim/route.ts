import { claimConnectorAccount } from "@/lib/connectors/oauth";
import { assertSupportedSource, getDemoRepository } from "@/lib/runtime/demo-state";

interface RouteContext {
  params: Promise<{
    source: string;
  }>;
}

const DEMO_ENCRYPTION_KEY = "BwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwc=";

export async function POST(request: Request, context: RouteContext): Promise<Response> {
  const params = await context.params;
  const source = assertSupportedSource(params.source);
  const body = (await request.json()) as { state?: string; sessionId?: string };
  const account = await claimConnectorAccount(getDemoRepository(), {
    authBaseUrl: process.env.CONNECTOR_AUTH_BASE_URL ?? "https://auth.tracesearch.tech",
    source,
    state: body.state ?? `state_${source}_demo`,
    sessionId: body.sessionId ?? `session_${source}_demo`,
    encryptionKeyBase64: process.env.TOKEN_ENCRYPTION_KEY_BASE64 ?? DEMO_ENCRYPTION_KEY,
    fetcher: fetch,
  });
  return Response.json({ account });
}
