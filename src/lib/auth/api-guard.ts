import {
  authorizedSessionUser,
  type AuthSessionUser,
  type AuthorizedSessionUser,
} from "@/lib/auth/authorization";
import { requiredAllowedEmails, type AuthRuntimeEnv } from "@/lib/auth/config";
import { E2E_AUTH_USER_HEADER, e2eAuthorizedSessionUser } from "@/lib/auth/e2e";

interface AuthSession {
  user?: AuthSessionUser | null;
}

interface AuthSessionError {
  message?: string | null;
}

interface AuthSessionResult {
  data: AuthSession | null;
  error: AuthSessionError | null;
}

export interface ApiAuthGuardDeps {
  env: AuthRuntimeEnv;
  getSession: () => Promise<AuthSessionResult>;
}

function apiAuthErrorResponse(
  code: string,
  message: string,
  status: number,
  context: Record<string, unknown>,
): Response {
  return Response.json(
    {
      error: {
        code,
        message,
        context,
      },
    },
    { status },
  );
}

function unauthenticatedResponse(context: Record<string, unknown>): Response {
  return apiAuthErrorResponse(
    "authentication_required",
    "Authentication is required to access this API route",
    401,
    context,
  );
}

function forbiddenResponse(context: Record<string, unknown>): Response {
  return apiAuthErrorResponse(
    "authorization_required",
    "The authenticated user is not allowed to access this API route",
    403,
    context,
  );
}

export async function authorizeApiRequest(
  request: Request,
  deps: ApiAuthGuardDeps,
): Promise<AuthorizedSessionUser | Response> {
  const allowedEmails = requiredAllowedEmails(deps.env);
  const e2eHeader = request.headers.get(E2E_AUTH_USER_HEADER);
  const e2eUser = e2eAuthorizedSessionUser(deps.env, e2eHeader, allowedEmails);
  if (e2eUser) {
    return e2eUser;
  }
  if (e2eHeader) {
    return forbiddenResponse({
      authPath: "e2e",
      email: e2eHeader,
    });
  }

  const { data: session, error } = await deps.getSession();
  if (error) {
    return unauthenticatedResponse({
      reason: "session_lookup_failed",
      message: error.message ?? "Failed to load auth session",
    });
  }
  if (!session?.user) {
    return unauthenticatedResponse({
      reason: "missing_session",
    });
  }
  const user = authorizedSessionUser(session.user, allowedEmails);
  if (!user) {
    return forbiddenResponse({
      authPath: "neon",
      email: session.user.email ?? null,
    });
  }
  return user;
}
