import { UpstreamServiceError, ValidationFailureError } from "@/lib/domain/errors";
import type { ConnectorAccountRecord, SourceType } from "@/lib/domain/types";
import { decryptConnectorToken, encryptConnectorToken } from "@/lib/connectors/tokens";
import { buildConnectorAccountId } from "@/lib/runtime/workspace-ids";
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

interface BuildConnectorAuthStartUrlArgs {
  authServiceUrl: string;
  source: string;
  state: string;
  sessionId: string;
}

interface ClaimConnectorAccountArgs {
  authServiceUrl: string;
  source: SourceType;
  state: string;
  sessionId: string;
  workspaceId: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
}

interface RefreshConnectorAccountArgs {
  authServiceUrl: string;
  source: SourceType;
  refreshToken: string;
  encryptionKeyBase64: string;
  fetcher: Fetcher;
}

interface RefreshStoredConnectorAccountArgs {
  authServiceUrl: string;
  source: SourceType;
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

function hasTokenField(value: string | undefined): value is string {
  return value !== undefined;
}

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

type HostedTokenResponse = HostedClaimResponse & {
  accessToken: string;
  refreshToken: string;
  expiresAt: number;
};

function assertResponseIncludesTokenFields(
  source: SourceType,
  claim: HostedClaimResponse,
  message: string,
): asserts claim is HostedTokenResponse {
  const hasRefreshToken =
    source === "notion" ? hasTokenField(claim.refreshToken) : Boolean(claim.refreshToken);
  if (!claim.accessToken || !hasRefreshToken || typeof claim.expiresAt !== "number") {
    throw new UpstreamServiceError(message, {
      source,
      claim,
    });
  }
}

function assertClaimIncludesTokenFields(
  source: SourceType,
  claim: HostedClaimResponse,
): asserts claim is HostedTokenResponse {
  assertResponseIncludesTokenFields(source, claim, "Connector claim omitted required token fields");
}

function assertRefreshIncludesTokenFields(
  source: SourceType,
  claim: HostedClaimResponse,
): asserts claim is HostedTokenResponse {
  assertResponseIncludesTokenFields(source, claim, "Connector refresh omitted required token fields");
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

export function buildConnectorAuthStartUrl(args: BuildConnectorAuthStartUrlArgs): URL {
  const source = assertSourceType(args.source);
  const url = new URL(`/${connectorPath(source)}/oauth/start`, args.authServiceUrl);
  url.searchParams.set("state", args.state);
  url.searchParams.set("session_id", args.sessionId);
  return url;
}

export async function claimConnectorAccount(
  repository: SkillLayerRepository,
  args: ClaimConnectorAccountArgs,
): Promise<ConnectorAccountRecord> {
  const url = new URL(`/${connectorPath(args.source)}/oauth/claim`, args.authServiceUrl);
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
  assertClaimIncludesTokenFields(args.source, claim);

  const now = new Date().toISOString();
  const accountExternalId = externalAccountId(args.source, claim);
  const accountExternalName = externalAccountName(args.source, claim);
  const account: ConnectorAccountRecord = {
    id: buildConnectorAccountId({
      externalAccountId: accountExternalId,
      source: args.source,
      workspaceId: args.workspaceId,
    }),
    source: args.source,
    externalAccountId: accountExternalId,
    externalAccountName: accountExternalName,
    encryptedAccessToken: encryptConnectorToken(claim.accessToken, args.encryptionKeyBase64),
    encryptedRefreshToken: encryptConnectorToken(claim.refreshToken, args.encryptionKeyBase64),
    scopes: claim.scope ?? [],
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
  const url = new URL(`/${connectorPath(args.source)}/oauth/refresh`, args.authServiceUrl);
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
  assertRefreshIncludesTokenFields(args.source, claim);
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

export async function refreshStoredConnectorAccount(
  repository: SkillLayerRepository,
  args: RefreshStoredConnectorAccountArgs,
): Promise<ConnectorAccountRecord> {
  const existingAccount = await repository.getConnectorAccount(args.source);
  if (!existingAccount) {
    throw new ValidationFailureError("Connector account must exist before refresh", {
      source: args.source,
    });
  }
  const refreshToken = decryptConnectorToken(
    existingAccount.encryptedRefreshToken,
    args.encryptionKeyBase64,
  );
  if (refreshToken.trim().length === 0) {
    throw new ValidationFailureError(
      "Connector account does not include a refresh token; reconnect the connector before refresh",
      {
        source: args.source,
      },
    );
  }
  return refreshConnectorAccount(repository, {
    authServiceUrl: args.authServiceUrl,
    source: args.source,
    refreshToken,
    encryptionKeyBase64: args.encryptionKeyBase64,
    fetcher: args.fetcher,
  });
}
