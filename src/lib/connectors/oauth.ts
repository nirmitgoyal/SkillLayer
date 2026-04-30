import { createCipheriv, randomBytes } from "node:crypto";
import { UpstreamServiceError, ValidationFailureError } from "@/lib/domain/errors";
import type { ConnectorAccountRecord, SourceType } from "@/lib/domain/types";
import type { SkillLayerRepository } from "@/lib/storage/repository";

export class UnsupportedConnectorSourceError extends ValidationFailureError {
  constructor(source: string) {
    super(`Unsupported connector source: ${source}`, { source });
  }
}

export class ConnectorClaimNotReadyError extends UpstreamServiceError {
  constructor(source: SourceType, state: string, sessionId: string) {
    super("Connector OAuth claim is not ready", { source, state, sessionId });
  }
}

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

interface BuildConnectorStartUrlArgs {
  authBaseUrl: string;
  source: string;
  state: string;
  sessionId: string;
}

interface ClaimConnectorAccountArgs {
  authBaseUrl: string;
  source: SourceType;
  state: string;
  sessionId: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
}

interface RefreshConnectorAccountArgs {
  authBaseUrl: string;
  source: SourceType;
  refreshToken: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
}

interface HostedClaimResponse {
  ready: boolean;
  accessToken?: string;
  refreshToken?: string;
  expiresAt?: number;
  teamId?: string;
  teamName?: string;
  userId?: string;
  workspaceId?: string;
  workspaceName?: string;
  accountId?: string;
  email?: string;
  userEmail?: string;
  userName?: string;
  scope?: string[];
}

const REQUIRED_SCOPES: Record<SourceType, readonly string[]> = {
  slack: [
    "channels:read",
    "groups:read",
    "im:read",
    "mpim:read",
    "channels:history",
    "groups:history",
    "im:history",
    "mpim:history",
    "users:read",
  ],
  notion: [],
  gmail: [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.readonly",
  ],
  linear: ["read"],
};

function assertSourceType(source: string): SourceType {
  if (source === "slack" || source === "notion" || source === "gmail" || source === "linear") {
    return source;
  }
  throw new UnsupportedConnectorSourceError(source);
}

function connectorPath(source: SourceType): string {
  return source;
}

function expiryToIso(expiresAt: number): string {
  return new Date(expiresAt).toISOString();
}

function externalAccountId(source: SourceType, claim: HostedClaimResponse): string {
  if (source === "slack") {
    return claim.teamId ?? claim.userId ?? "slack";
  }
  if (source === "notion") {
    return claim.workspaceId ?? "notion";
  }
  if (source === "gmail") {
    return claim.accountId ?? claim.email ?? "gmail";
  }
  return claim.userEmail ?? claim.userId ?? "linear";
}

function externalAccountName(source: SourceType, claim: HostedClaimResponse): string {
  if (source === "slack") {
    return claim.teamName ?? "Slack";
  }
  if (source === "notion") {
    return claim.workspaceName ?? "Notion";
  }
  if (source === "gmail") {
    return claim.email ?? "Gmail";
  }
  return claim.userName ?? claim.userEmail ?? "Linear";
}

export function buildConnectorStartUrl(args: BuildConnectorStartUrlArgs): URL {
  const source = assertSourceType(args.source);
  const url = new URL(`/${connectorPath(source)}/oauth/start`, args.authBaseUrl);
  url.searchParams.set("state", args.state);
  url.searchParams.set("session_id", args.sessionId);
  const scopes = REQUIRED_SCOPES[source];
  if (scopes.length > 0) {
    url.searchParams.set("required_scopes", scopes.join(","));
  }
  return url;
}

export function encryptConnectorToken(token: string, encryptionKeyBase64: string): string {
  if (token.startsWith("plain:")) {
    return token;
  }
  const key = Buffer.from(encryptionKeyBase64, "base64");
  if (key.length !== 32) {
    throw new ValidationFailureError("TOKEN_ENCRYPTION_KEY_BASE64 must decode to 32 bytes", {
      actualLength: key.length,
    });
  }
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const encrypted = Buffer.concat([cipher.update(token, "utf8"), cipher.final()]);
  const authTag = cipher.getAuthTag();
  return `${iv.toString("base64")}:${authTag.toString("base64")}:${encrypted.toString("base64")}`;
}

async function readJsonResponse<T>(response: Response, source: SourceType): Promise<T> {
  const responseBody = await response.text();
  if (!response.ok) {
    throw new UpstreamServiceError("Connector auth service returned a non-2xx response", {
      source,
      status: response.status,
      responseBody,
    });
  }
  return JSON.parse(responseBody) as T;
}

export async function claimConnectorAccount(
  repository: SkillLayerRepository,
  args: ClaimConnectorAccountArgs,
): Promise<ConnectorAccountRecord> {
  const url = new URL(`/${connectorPath(args.source)}/oauth/claim`, args.authBaseUrl);
  const response = await args.fetcher(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      state: args.state,
      sessionId: args.sessionId,
    }),
  });
  const claim = await readJsonResponse<HostedClaimResponse>(response, args.source);

  if (!claim.ready) {
    throw new ConnectorClaimNotReadyError(args.source, args.state, args.sessionId);
  }
  if (!claim.accessToken || !claim.refreshToken || !claim.expiresAt) {
    throw new UpstreamServiceError("Connector claim omitted required token fields", {
      source: args.source,
      claim,
    });
  }

  const now = new Date().toISOString();
  const account: ConnectorAccountRecord = {
    id: `conn_${args.source}_${externalAccountId(args.source, claim)}`,
    source: args.source,
    externalAccountId: externalAccountId(args.source, claim),
    externalAccountName: externalAccountName(args.source, claim),
    encryptedAccessToken: encryptConnectorToken(claim.accessToken, args.encryptionKeyBase64),
    encryptedRefreshToken: encryptConnectorToken(claim.refreshToken, args.encryptionKeyBase64),
    scopes: claim.scope ?? REQUIRED_SCOPES[args.source].slice(),
    expiresAt: expiryToIso(claim.expiresAt),
    createdAt: now,
    updatedAt: now,
  };

  return repository.saveConnectorAccount(account);
}

export async function refreshConnectorAccount(
  repository: SkillLayerRepository,
  args: RefreshConnectorAccountArgs,
): Promise<ConnectorAccountRecord> {
  const existingAccount = await repository.getConnectorAccount(args.source);
  if (!existingAccount) {
    throw new ValidationFailureError("Connector account must exist before refresh", {
      source: args.source,
    });
  }
  const url = new URL(`/${connectorPath(args.source)}/oauth/refresh`, args.authBaseUrl);
  const response = await args.fetcher(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      refreshToken: args.refreshToken,
    }),
  });
  const claim = await readJsonResponse<HostedClaimResponse>(response, args.source);
  if (!claim.accessToken || !claim.refreshToken || !claim.expiresAt) {
    throw new UpstreamServiceError("Connector refresh omitted required token fields", {
      source: args.source,
      claim,
    });
  }
  const refreshedAccount: ConnectorAccountRecord = {
    ...existingAccount,
    encryptedAccessToken: encryptConnectorToken(claim.accessToken, args.encryptionKeyBase64),
    encryptedRefreshToken: encryptConnectorToken(claim.refreshToken, args.encryptionKeyBase64),
    scopes: claim.scope ?? existingAccount.scopes,
    expiresAt: expiryToIso(claim.expiresAt),
    updatedAt: new Date().toISOString(),
  };
  return repository.saveConnectorAccount(refreshedAccount);
}
