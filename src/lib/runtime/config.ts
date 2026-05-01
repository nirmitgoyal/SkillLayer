import { RuntimeConfigurationError } from "@/lib/domain/errors";

export interface OperationalRuntimeConfig {
  authServiceUrl: string;
  databaseUrl: string;
  encryptionKeyBase64: string;
  linearPageSize: number;
  linearRetryCount: number;
  notionPageSize: number;
  notionRetryCount: number;
  slackPageSize: number;
  slackRetryCount: number;
  workspaceId: string;
}

export interface ConnectorAuthRuntimeConfig {
  authServiceUrl: string;
}

type RuntimeEnv = Record<string, string | undefined>;

const DEFAULT_CONNECTOR_AUTH_SERVICE_URL = "https://auth.tracesearch.tech";
const DEFAULT_LINEAR_SYNC_PAGE_SIZE = 50;
const DEFAULT_LINEAR_SYNC_RETRY_COUNT = 1;
const DEFAULT_NOTION_SYNC_PAGE_SIZE = 50;
const DEFAULT_NOTION_SYNC_RETRY_COUNT = 1;
const DEFAULT_SLACK_SYNC_PAGE_SIZE = 100;
const DEFAULT_SLACK_SYNC_RETRY_COUNT = 1;

const CONNECTOR_AUTH_SERVICE_ENV_NAMES = [
  "CONNECTOR_AUTH_SERVICE_URL",
  "CONNECTOR_AUTH_BASE_URL",
  "SLACK_AUTH_SERVICE_URL",
] as const;

function requiredEnv(env: RuntimeEnv, name: string): string {
  const value = env[name];
  if (!value) {
    throw new RuntimeConfigurationError(`Required runtime environment variable is missing: ${name}`, {
      name,
    });
  }
  return value;
}

function optionalEnv(env: RuntimeEnv, name: string): string | null {
  const value = env[name]?.trim();
  return value && value.length > 0 ? value : null;
}

function parsePositiveIntegerValue(name: string, rawValue: string): number {
  const value = Number(rawValue);
  if (!Number.isInteger(value) || value <= 0) {
    throw new RuntimeConfigurationError("Runtime environment variable must be a positive integer", {
      name,
      value: rawValue,
    });
  }
  return value;
}

function optionalPositiveInteger(env: RuntimeEnv, name: string, fallbackValue: number): number {
  const rawValue = optionalEnv(env, name);
  if (!rawValue) {
    return fallbackValue;
  }
  return parsePositiveIntegerValue(name, rawValue);
}

function validateEncryptionKey(encryptionKeyBase64: string): void {
  const key = Buffer.from(encryptionKeyBase64, "base64");
  if (key.length !== 32) {
    throw new RuntimeConfigurationError("TOKEN_ENCRYPTION_KEY_BASE64 must decode to 32 bytes", {
      actualLength: key.length,
    });
  }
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

function connectorAuthServiceUrl(env: RuntimeEnv): string {
  for (const name of CONNECTOR_AUTH_SERVICE_ENV_NAMES) {
    const value = optionalEnv(env, name);
    if (value) {
      return validateHttpUrl(value, name);
    }
  }
  return DEFAULT_CONNECTOR_AUTH_SERVICE_URL;
}

function databaseUrl(env: RuntimeEnv): string {
  const value = optionalEnv(env, "DATABASE_URL") ?? optionalEnv(env, "NEON_DATABASE_URL");
  if (!value) {
    throw new RuntimeConfigurationError(
      "Required runtime environment variable is missing: DATABASE_URL",
      {
        aliases: ["DATABASE_URL", "NEON_DATABASE_URL"],
      },
    );
  }
  return value;
}

export function loadConnectorAuthRuntimeConfig(env: RuntimeEnv): ConnectorAuthRuntimeConfig {
  return {
    authServiceUrl: connectorAuthServiceUrl(env),
  };
}

export function loadOperationalRuntimeConfig(env: RuntimeEnv): OperationalRuntimeConfig {
  const encryptionKeyBase64 = requiredEnv(env, "TOKEN_ENCRYPTION_KEY_BASE64");
  validateEncryptionKey(encryptionKeyBase64);
  return {
    authServiceUrl: connectorAuthServiceUrl(env),
    databaseUrl: databaseUrl(env),
    encryptionKeyBase64,
    linearPageSize: optionalPositiveInteger(env, "LINEAR_SYNC_PAGE_SIZE", DEFAULT_LINEAR_SYNC_PAGE_SIZE),
    linearRetryCount: optionalPositiveInteger(env, "LINEAR_SYNC_RETRY_COUNT", DEFAULT_LINEAR_SYNC_RETRY_COUNT),
    notionPageSize: optionalPositiveInteger(env, "NOTION_SYNC_PAGE_SIZE", DEFAULT_NOTION_SYNC_PAGE_SIZE),
    notionRetryCount: optionalPositiveInteger(env, "NOTION_SYNC_RETRY_COUNT", DEFAULT_NOTION_SYNC_RETRY_COUNT),
    slackPageSize: optionalPositiveInteger(env, "SLACK_SYNC_PAGE_SIZE", DEFAULT_SLACK_SYNC_PAGE_SIZE),
    slackRetryCount: optionalPositiveInteger(env, "SLACK_SYNC_RETRY_COUNT", DEFAULT_SLACK_SYNC_RETRY_COUNT),
    workspaceId: requiredEnv(env, "SKILLLAYER_WORKSPACE_ID"),
  };
}
