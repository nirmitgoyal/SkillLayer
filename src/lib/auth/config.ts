import { RuntimeConfigurationError } from "@/lib/domain/errors";

export type AuthRuntimeEnv = Record<string, string | undefined>;

export interface NeonAuthServerConfig {
  baseUrl: string;
  cookieSecret: string;
}

function optionalEnv(env: AuthRuntimeEnv, name: string): string | null {
  const value = env[name]?.trim();
  return value && value.length > 0 ? value : null;
}

function requiredEnv(env: AuthRuntimeEnv, name: string): string {
  const value = optionalEnv(env, name);
  if (!value) {
    throw new RuntimeConfigurationError(`Required runtime environment variable is missing: ${name}`, {
      name,
    });
  }
  return value;
}

function validateHttpUrl(value: string, name: string): string {
  try {
    const url = new URL(value);
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      throw new RuntimeConfigurationError("Runtime environment variable must be an HTTP URL", {
        name,
        value,
      });
    }
    return value;
  } catch (error) {
    if (error instanceof RuntimeConfigurationError) {
      throw error;
    }
    throw new RuntimeConfigurationError("Runtime environment variable must be a valid URL", {
      name,
      value,
      error: error instanceof Error ? error.message : "Unknown URL parse error",
    });
  }
}

function validateCookieSecret(value: string): string {
  if (value.length < 32) {
    throw new RuntimeConfigurationError("NEON_AUTH_COOKIE_SECRET must contain at least 32 characters", {
      actualLength: value.length,
      minimumLength: 32,
    });
  }
  return value;
}

export function loadNeonAuthServerConfig(env: AuthRuntimeEnv): NeonAuthServerConfig {
  return {
    baseUrl: validateHttpUrl(requiredEnv(env, "NEON_AUTH_BASE_URL"), "NEON_AUTH_BASE_URL"),
    cookieSecret: validateCookieSecret(requiredEnv(env, "NEON_AUTH_COOKIE_SECRET")),
  };
}

export function requiredAllowedEmails(env: AuthRuntimeEnv): string {
  return requiredEnv(env, "AUTH_ALLOWED_EMAILS");
}
