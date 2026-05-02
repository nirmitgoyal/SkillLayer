import { afterEach, describe, expect, it, vi } from "vitest";
import { rejectUnauthorizedApiRequest } from "@/lib/auth/api-route";
import { E2E_AUTH_USER_HEADER } from "@/lib/auth/e2e";
import {
  authorizeApiRequest,
  type ApiAuthGuardDeps,
} from "@/lib/auth/api-guard";

function testRequest(headers: HeadersInit): Request {
  return new Request("https://skilllayer.example/api/skills", {
    headers,
  });
}

async function responseBody(response: Response): Promise<unknown> {
  return response.json() as Promise<unknown>;
}

describe("API auth guard", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("returns 401 before handler logic when no session is present", async () => {
    const getSession = vi.fn(async () => ({
      data: null,
      error: null,
    }));
    const deps: ApiAuthGuardDeps = {
      env: {
        AUTH_ALLOWED_EMAILS: "ada@example.com",
      },
      getSession,
    };

    const result = await authorizeApiRequest(testRequest({}), deps);

    expect(result).toBeInstanceOf(Response);
    const response = result as Response;
    expect(response.status).toBe(401);
    expect(await responseBody(response)).toMatchObject({
      error: {
        code: "authentication_required",
      },
    });
    expect(getSession).toHaveBeenCalledOnce();
  });

  it("returns 403 for authenticated Neon users outside the allowlist", async () => {
    const deps: ApiAuthGuardDeps = {
      env: {
        AUTH_ALLOWED_EMAILS: "ada@example.com",
      },
      getSession: vi.fn(async () => ({
        data: {
          user: {
            email: "mallory@example.com",
            id: "user_mallory",
            image: null,
            name: "Mallory",
          },
        },
        error: null,
      })),
    };

    const result = await authorizeApiRequest(testRequest({}), deps);

    expect(result).toBeInstanceOf(Response);
    const response = result as Response;
    expect(response.status).toBe(403);
    expect(await responseBody(response)).toMatchObject({
      error: {
        code: "authorization_required",
        context: {
          authPath: "neon",
          email: "mallory@example.com",
        },
      },
    });
  });

  it("authorizes the non-production e2e user without reading the Neon session", async () => {
    const getSession = vi.fn(async () => ({
      data: null,
      error: null,
    }));
    const deps: ApiAuthGuardDeps = {
      env: {
        AUTH_ALLOWED_EMAILS: "support-ops@example.com",
        NODE_ENV: "test",
        SKILLLAYER_E2E_AUTH_EMAIL: "support-ops@example.com",
      },
      getSession,
    };

    const result = await authorizeApiRequest(
      testRequest({
        [E2E_AUTH_USER_HEADER]: "support-ops@example.com",
      }),
      deps,
    );

    expect(result).not.toBeInstanceOf(Response);
    expect(result).toMatchObject({
      email: "support-ops@example.com",
      id: "user_e2e",
    });
    expect(getSession).not.toHaveBeenCalled();
  });

  it("returns 403 for non-production e2e users outside the allowlist", async () => {
    const getSession = vi.fn(async () => ({
      data: null,
      error: null,
    }));
    const deps: ApiAuthGuardDeps = {
      env: {
        AUTH_ALLOWED_EMAILS: "ada@example.com",
        NODE_ENV: "test",
        SKILLLAYER_E2E_AUTH_EMAIL: "support-ops@example.com",
      },
      getSession,
    };

    const result = await authorizeApiRequest(
      testRequest({
        [E2E_AUTH_USER_HEADER]: "support-ops@example.com",
      }),
      deps,
    );

    expect(result).toBeInstanceOf(Response);
    const response = result as Response;
    expect(response.status).toBe(403);
    expect(getSession).not.toHaveBeenCalled();
  });

  it("loads the Neon auth route without requiring auth env at import time", async () => {
    vi.stubEnv("NEON_AUTH_BASE_URL", "");
    vi.stubEnv("NEON_AUTH_COOKIE_SECRET", "");

    const route = await import("@/app/api/auth/[...path]/route");

    expect(route.GET).toBeTypeOf("function");
    expect(route.POST).toBeTypeOf("function");
  });

  it("authorizes e2e API requests without loading Neon auth configuration", async () => {
    vi.stubEnv("AUTH_ALLOWED_EMAILS", "support-ops@example.com");
    vi.stubEnv("NODE_ENV", "test");
    vi.stubEnv("SKILLLAYER_E2E_AUTH_EMAIL", "support-ops@example.com");
    vi.stubEnv("NEON_AUTH_BASE_URL", "");
    vi.stubEnv("NEON_AUTH_COOKIE_SECRET", "");

    const result = await rejectUnauthorizedApiRequest(
      testRequest({
        [E2E_AUTH_USER_HEADER]: "support-ops@example.com",
      }),
    );

    expect(result).toBeNull();
  });
});
