import { authorizedSessionUser, type AuthorizedSessionUser } from "@/lib/auth/authorization";

type E2EAuthEnv = Record<string, string | undefined>;

export const E2E_AUTH_REQUEST_HEADER = "x-skilllayer-e2e-auth";
export const E2E_AUTH_USER_HEADER = "x-skilllayer-e2e-auth-email";
export const E2E_AUTH_COOKIE_NAME = "skilllayer-e2e-auth";
export const E2E_AUTH_QUERY_PARAM = "e2e_auth";

function nonProductionE2EEmail(env: E2EAuthEnv): string | null {
  if (env.NODE_ENV === "production") {
    return null;
  }
  const email = env.SKILLLAYER_E2E_AUTH_EMAIL?.trim();
  return email && email.length > 0 ? email : null;
}

export function e2eAuthEmailForRequest(env: E2EAuthEnv, headerValue: string | null): string | null {
  if (headerValue !== "1") {
    return null;
  }
  return nonProductionE2EEmail(env);
}

export function e2eAuthorizedSessionUser(
  env: E2EAuthEnv,
  headerValue: string | null,
  rawAllowedEmails: string,
): AuthorizedSessionUser | null {
  const email = nonProductionE2EEmail(env);
  if (!email || headerValue !== email) {
    return null;
  }
  return authorizedSessionUser(
    {
      email,
      id: "user_e2e",
      image: null,
      name: "Support Ops Lead",
    },
    rawAllowedEmails,
  );
}
