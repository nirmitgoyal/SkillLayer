"use client";

import { useEffect, useRef, useState } from "react";
import { Button, Text } from "@opal/components";
import { SvgGithub } from "@opal/icons";

import * as SettingsLayouts from "@/layouts/settings-layouts";
import GitHubReconnectBanner from "@/sections/skilllayer/GitHubReconnectBanner";
import {
  getGitHubReconnectBannerSpec,
  requestGitHubInstallRedirect,
  resolveRepoPickerMode,
  submitGitHubCallback,
  useGitHubConnectStatus,
  type CallbackOutcome,
} from "@/lib/trustPacket/githubConnect";

const TRUST_PERMISSIONS = [
  {
    label: "Contents (write)",
    detail: "Create branches and commit skill files in the repo you choose.",
  },
  {
    label: "Pull requests (write)",
    detail: "Open and update draft pull requests for you to review.",
  },
  {
    label: "Metadata (read)",
    detail: "Read basic repo info to target the right repository.",
  },
] as const;

export default function GitHubConnectPanel() {
  const { data: status, isLoading, error, mutate } = useGitHubConnectStatus();
  const [showTrustPanel, setShowTrustPanel] = useState(false);
  const [outcome, setOutcome] = useState<CallbackOutcome | null>(null);
  const [redirecting, setRedirecting] = useState(false);
  const outcomeHeadingRef = useRef<HTMLHeadingElement>(null);

  // D-F3/D-F8: on callback return, resolve the outcome and move focus to it.
  useEffect(() => {
    if (typeof window === "undefined") return;
    const search = new URLSearchParams(window.location.search);
    if (
      search.has("state") ||
      search.has("installation_id") ||
      search.has("setup_action")
    ) {
      // Strip the burned callback params before firing the request so a reload
      // (or React StrictMode's double-invoke) can't replay the spent Redis state
      // into a CSRF_FAILURE. replaceState avoids a navigation.
      window.history.replaceState(null, "", window.location.pathname);
      submitGitHubCallback(search).then((result) => {
        setOutcome(result);
        // Revalidate status so a successful connect flips the panel to
        // "Connected" instead of leaving the stale "Not connected" CTA.
        if (result.kind === "success") {
          mutate();
        }
      });
    }
  }, [mutate]);

  useEffect(() => {
    if (outcome) outcomeHeadingRef.current?.focus();
  }, [outcome]);

  async function handleContinueToGitHub() {
    setRedirecting(true);
    try {
      const url = await requestGitHubInstallRedirect();
      window.location.assign(url);
    } catch {
      setRedirecting(false);
      setOutcome({
        kind: "generic_error",
        heading: "Couldn't start the GitHub connection",
        body: "Starting the GitHub install failed. Check that the App is configured, then try again.",
      });
    }
  }

  function handleGrantRepository() {
    handleContinueToGitHub();
  }

  return (
    <SettingsLayouts.Root>
      <SettingsLayouts.Header
        icon={SvgGithub}
        title="GitHub for skill authoring"
        description="Connect a GitHub repository so SkiLLLayer can open draft pull requests for new skills."
      />
      <SettingsLayouts.Body>
        <div className="flex flex-col gap-4">
          {/* aria-live region for callback announcements (D-F8) */}
          <div aria-live="polite">
            {outcome && (
              <section className="flex flex-col gap-2 rounded-08 border border-border-02 bg-background-tint-02 p-4">
                <h2
                  ref={outcomeHeadingRef}
                  tabIndex={-1}
                  className="outline-none"
                >
                  <Text as="span" font="main-ui-action" color="text-05">
                    {outcome.heading}
                  </Text>
                </h2>
                <Text as="p" font="secondary-body" color="text-03">
                  {outcome.body}
                </Text>
                {outcome.kind === "no_repos_granted" && (
                  <div className="flex">
                    <Button
                      prominence="secondary"
                      size="sm"
                      onClick={handleGrantRepository}
                    >
                      Grant a repository on GitHub
                    </Button>
                  </div>
                )}
              </section>
            )}
          </div>

          {isLoading && (
            <Text as="p" font="secondary-body" color="text-03">
              Checking GitHub connection…
            </Text>
          )}

          {error && !isLoading && (
            <Text as="p" font="secondary-body" color="text-03">
              Couldn&apos;t load the GitHub connection status. Reload to try
              again.
            </Text>
          )}

          {!isLoading && status && status.connected && (
            <div className="flex flex-col gap-4">
              <Text as="p" font="main-ui-action" color="text-05">
                {`Connected to ${status.target_repo ?? ""}`}
              </Text>
              {/* Repo target — read-only; re-selection locked out of V1 (D-F4/D-13). */}
              <Text as="p" font="secondary-body" color="text-03">
                {`Skills will land in ${status.target_repo ?? ""}. Re-targeting ships later.`}
              </Text>
              {(() => {
                const spec = getGitHubReconnectBannerSpec(
                  status.publish_state,
                  status.target_repo ?? ""
                );
                return spec ? (
                  <GitHubReconnectBanner
                    tier={spec.tier}
                    title={spec.title}
                    body={spec.body}
                    recoveryLabel={spec.recoveryLabel}
                    onRecover={handleContinueToGitHub}
                  />
                ) : null;
              })()}
              {/* Reconnect re-runs the install flow — re-grant access or
                  retarget the repo without disconnecting first. */}
              <div className="flex">
                <Button
                  prominence="secondary"
                  icon={SvgGithub}
                  onClick={handleContinueToGitHub}
                  disabled={redirecting}
                >
                  Reconnect GitHub
                </Button>
              </div>
            </div>
          )}

          {!isLoading && status && !status.connected && !showTrustPanel && (
            <div className="flex flex-col gap-2">
              <Text as="p" font="main-ui-action" color="text-05">
                Not connected
              </Text>
              <div className="flex">
                <Button
                  prominence="primary"
                  icon={SvgGithub}
                  onClick={() => setShowTrustPanel(true)}
                >
                  Connect GitHub
                </Button>
              </div>
            </div>
          )}

          {showTrustPanel && (
            <section className="flex flex-col gap-3 rounded-08 border border-border-02 bg-background-tint-02 p-4">
              <Text as="h2" font="main-ui-action" color="text-05">
                Before you continue
              </Text>
              <ul className="flex flex-col gap-2">
                {TRUST_PERMISSIONS.map((perm) => (
                  <li key={perm.label}>
                    <Text as="span" font="main-ui-action" color="text-05">
                      {`${perm.label}: `}
                    </Text>
                    <Text as="span" font="secondary-body" color="text-03">
                      {perm.detail}
                    </Text>
                  </li>
                ))}
              </ul>
              <Text as="p" font="secondary-body" color="text-03">
                You can revoke SkiLLLayer&apos;s access any time from your
                GitHub org&apos;s Installed Apps settings.
              </Text>
              <Text as="p" font="secondary-body" color="text-03">
                SkiLLLayer never merges or runs code — every skill lands as a
                draft PR you review and merge on GitHub. It never touches code
                outside the skills it authors.
              </Text>
              <div className="flex gap-2">
                <Button
                  prominence="primary"
                  icon={SvgGithub}
                  onClick={handleContinueToGitHub}
                  disabled={redirecting}
                >
                  Continue to GitHub
                </Button>
                <Button
                  prominence="secondary"
                  onClick={() => setShowTrustPanel(false)}
                >
                  Cancel
                </Button>
              </div>
            </section>
          )}
        </div>
      </SettingsLayouts.Body>
    </SettingsLayouts.Root>
  );
}

// Referenced for the repo-picker cardinality contract (D-F4); the live picker
// list renders when a future status payload returns multiple granted repos.
export { resolveRepoPickerMode };
