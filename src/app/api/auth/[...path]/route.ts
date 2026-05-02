interface AuthRouteContext {
  params: Promise<{
    path: string[];
  }>;
}

type AuthRouteMethod = "DELETE" | "GET" | "PATCH" | "POST" | "PUT";

async function handleAuthRequest(
  method: AuthRouteMethod,
  request: Request,
  context: AuthRouteContext,
): Promise<Response> {
  const { getAuth } = await import("@/lib/auth/server");
  const handlers = getAuth().handler();
  return handlers[method](request, context);
}

export async function DELETE(request: Request, context: AuthRouteContext): Promise<Response> {
  return handleAuthRequest("DELETE", request, context);
}

export async function GET(request: Request, context: AuthRouteContext): Promise<Response> {
  return handleAuthRequest("GET", request, context);
}

export async function PATCH(request: Request, context: AuthRouteContext): Promise<Response> {
  return handleAuthRequest("PATCH", request, context);
}

export async function POST(request: Request, context: AuthRouteContext): Promise<Response> {
  return handleAuthRequest("POST", request, context);
}

export async function PUT(request: Request, context: AuthRouteContext): Promise<Response> {
  return handleAuthRequest("PUT", request, context);
}
