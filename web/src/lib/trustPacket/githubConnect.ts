import useSWR from "swr";

import {
  errorHandlingFetcher,
  skipRetryOnAuthError,
  FetchError,
} from "@/lib/fetcher";

// API paths (through-the-frontend, never :8080)
export const GITHUB_STATUS_API = "/api/trust-packet/github/status";
export const GITHUB_INSTALL_API = "/api/trust-packet/github/install";
export const GITHUB_CALLBACK_API = "/api/trust-packet/github/callback";

// Wire types
export type GitHubPublishReconnectState =
  | "app_uninstalled"
  | "permission_denied"
  | "repo_moved";

export interface GitHubConnectStatusResponse {
  connected: boolean;
  account_login: string | null;
  target_repo: string | null; // "owner/repo"
  publish_state: GitHubPublishReconnectState | null;
}

interface InstallRedirectResponse {
  redirect_url: string;
}

interface CallbackSuccessBody {
  status: "success" | "abandoned";
  account_login?: string | null;
  target_repo?: string | null;
}

// Status hook
export function useGitHubConnectStatus() {
  return useSWR<GitHubConnectStatusResponse>(
    GITHUB_STATUS_API,
    errorHandlingFetcher,
    {
      onErrorRetry: skipRetryOnAuthError,
    }
  );
}

// Install redirect (FULL_ADMIN)
export async function requestGitHubInstallRedirect(): Promise<string> {
  const res = await fetch(GITHUB_INSTALL_API, { method: "GET" });
  if (!res.ok) {
    const info = await res.json().catch(() => ({}));
    throw new FetchError(
      info?.detail ?? "Failed to start GitHub install",
      res.status,
      info
    );
  }
  const body = (await res.json()) as InstallRedirectResponse;
  return body.redirect_url;
}

// Callback outcomes — the 7 named, non-500 states
export const CALLBACK_OUTCOMES = [
  "success",
  "abandoned",
  "state_mismatch",
  "wrong_org",
  "no_admin_rights",
  "no_repos_granted",
  "pending_org_approval",
] as const;
export type CallbackOutcomeKind =
  | (typeof CALLBACK_OUTCOMES)[number]
  | "generic_error";

export interface CallbackOutcome {
  kind: CallbackOutcomeKind;
  heading: string;
  body: string;
  accountLogin?: string | null;
  targetRepo?: string | null;
}

interface CallbackResult {
  ok: boolean;
  body?: CallbackSuccessBody;
  errorCode?: string;
  detail?: string;
}

// Pure mapper — tested in isolation. NEVER returns a bare/unnamed 500 state.
// pending-org-approval and no-admin-rights both surface from the backend as
// TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS (install_api collapses setup_action=request
// into it); the no-admin copy already covers "ask an org owner to approve".
export function mapCallbackOutcome(result: CallbackResult): CallbackOutcome {
  if (result.ok) {
    if (result.body?.status === "success") {
      return {
        kind: "success",
        heading: "GitHub connected",
        body: `SkiLLLayer can now open draft pull requests in ${result.body.target_repo ?? "your repository"}.`,
        accountLogin: result.body.account_login,
        targetRepo: result.body.target_repo,
      };
    }
    return {
      kind: "abandoned",
      heading: "Connection not completed",
      body: "You left the GitHub install before finishing. Start again when you're ready.",
    };
  }
  switch (result.errorCode) {
    case "CSRF_FAILURE":
    case "TP_GITHUB_INSTALL_OAUTH_STATE_MISMATCH":
      return {
        kind: "state_mismatch",
        heading: "This connect link expired",
        body: "The connect link expired or didn't match your session. Start again.",
      };
    case "TP_GITHUB_INSTALL_WRONG_ORG":
      return {
        kind: "wrong_org",
        heading: "Installed under the wrong organization",
        body: "The App was installed under an unexpected account. Reinstall under the expected organization.",
      };
    case "TP_GITHUB_INSTALL_NO_ADMIN_RIGHTS":
      return {
        kind: "no_admin_rights",
        heading: "Org owner approval needed",
        body: "Ask a GitHub organization admin to approve the install. We'll connect once it's approved.",
      };
    case "TP_GITHUB_INSTALL_NO_REPOS_GRANTED":
      return {
        kind: "no_repos_granted",
        heading: "No repository granted",
        body: "The install was approved but no repository was granted. Grant a repository on GitHub to finish.",
      };
    default:
      return {
        kind: "generic_error",
        heading: "Couldn't complete the connection",
        body:
          result.detail ??
          "Something went wrong finishing the GitHub connection. Start again.",
      };
  }
}

export async function submitGitHubCallback(
  search: URLSearchParams
): Promise<CallbackOutcome> {
  const res = await fetch(`${GITHUB_CALLBACK_API}?${search.toString()}`, {
    method: "GET",
  });
  if (res.ok) {
    const body = (await res.json()) as CallbackSuccessBody;
    return mapCallbackOutcome({ ok: true, body });
  }
  const info = await res.json().catch(() => ({}));
  return mapCallbackOutcome({
    ok: false,
    errorCode: info?.error_code,
    detail: info?.detail,
  });
}

// Repo picker cardinality (0 / 1 / many)
export type RepoPickerMode = "grant" | "auto" | "select";
export function resolveRepoPickerMode(
  grantedRepos: readonly string[]
): RepoPickerMode {
  if (grantedRepos.length === 0) return "grant";
  if (grantedRepos.length === 1) return "auto";
  return "select";
}

// Reconnect banner spec (mirror getCandidateBannerSpec)
export type ReconnectBannerTier = "warning" | "error" | "neutral";
export interface GitHubReconnectBannerSpec {
  tier: ReconnectBannerTier;
  title: string;
  body: string;
  recoveryLabel: string;
}

export function getGitHubReconnectBannerSpec(
  publishState: GitHubPublishReconnectState | null,
  orgRepo: string
): GitHubReconnectBannerSpec | null {
  switch (publishState) {
    case "app_uninstalled":
      return {
        tier: "error",
        title: "GitHub App access was revoked",
        body: `SkiLLLayer can no longer open PRs in ${orgRepo}.`,
        recoveryLabel: "Reconnect GitHub",
      };
    case "permission_denied":
      return {
        tier: "error",
        title: "Repository access changed",
        body: "The granted repo is no longer accessible to the App.",
        recoveryLabel: "Review repo access",
      };
    case "repo_moved":
      return {
        tier: "warning",
        title: "Target repository unavailable",
        body: "The configured repo was moved or un-granted.",
        recoveryLabel: "Re-select repository",
      };
    default:
      return null;
  }
}
