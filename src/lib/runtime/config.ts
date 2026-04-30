import { RuntimeConfigurationError } from "@/lib/domain/errors";

export interface OperationalRuntimeConfig {
  authServiceUrl: string;
  databaseUrl: string;
  encryptionKeyBase64: string;
  slackPageSize: number;
  slackRetryCount: number;
  workspaceId: string;
}

type RuntimeEnv = Record<string, string | undefined>;

function requiredEnv(env: RuntimeEnv, name: string): string {
  const value = env[name];
  if (!value) {
    throw new RuntimeConfigurationError("Required runtime environment variable is missing", {
      name,
    });
  }
  return value;
}

function parsePositiveInteger(env: RuntimeEnv, name: string): number {
  const rawValue = requiredEnv(env, name);
  const value = Number(rawValue);
  if (!Number.isInteger(value) || value <= 0) {
    throw new RuntimeConfigurationError("Runtime environment variable must be a positive integer", {
      name,
      value: rawValue,
    });
  }
  return value;
}

function validateEncryptionKey(encryptionKeyBase64: string): void {
  const key = Buffer.from(encryptionKeyBase64, "base64");
  if (key.length !== 32) {
    throw new RuntimeConfigurationError("TOKEN_ENCRYPTION_KEY_BASE64 must decode to 32 bytes", {
      actualLength: key.length,
    });
  }
}

export function loadOperationalRuntimeConfig(env: RuntimeEnv): OperationalRuntimeConfig {
  const encryptionKeyBase64 = requiredEnv(env, "TOKEN_ENCRYPTION_KEY_BASE64");
  validateEncryptionKey(encryptionKeyBase64);
  return {
    authServiceUrl: requiredEnv(env, "CONNECTOR_AUTH_SERVICE_URL"),
    databaseUrl: requiredEnv(env, "DATABASE_URL"),
    encryptionKeyBase64,
    slackPageSize: parsePositiveInteger(env, "SLACK_SYNC_PAGE_SIZE"),
    slackRetryCount: parsePositiveInteger(env, "SLACK_SYNC_RETRY_COUNT"),
    workspaceId: requiredEnv(env, "SKILLLAYER_WORKSPACE_ID"),
  };
}
