import { Button, Text } from "@opal/components";
import { cn } from "@opal/utils";

import type { ReconnectBannerTier } from "@/lib/trustPacket/githubConnect";

// Reconnect states (publish_state): app_uninstalled | permission_denied | repo_moved.
// Spec mapping lives in getGitHubReconnectBannerSpec (web/src/lib/trustPacket/githubConnect.ts).

interface GitHubReconnectBannerProps {
  tier: ReconnectBannerTier;
  title: string;
  body: string;
  recoveryLabel?: string | null;
  onRecover?: () => void;
}

const TIER_CLASS: Record<ReconnectBannerTier, string> = {
  warning: "border-status-warning-02 bg-status-warning-00",
  error: "border-status-error-02 bg-status-error-00",
  neutral: "border-border-02 bg-background-tint-02",
};

export default function GitHubReconnectBanner({
  tier,
  title,
  body,
  recoveryLabel,
  onRecover,
}: GitHubReconnectBannerProps) {
  return (
    <section
      role={tier === "error" ? "alert" : "status"}
      className={cn(
        "flex min-w-0 flex-col gap-2 rounded-08 border p-4",
        TIER_CLASS[tier]
      )}
    >
      <Text as="h2" font="main-ui-action" color="text-05">
        {title}
      </Text>
      <Text as="p" font="secondary-body" color="text-03">
        {body}
      </Text>
      {recoveryLabel && (
        <div className="flex">
          <Button prominence="secondary" size="sm" onClick={onRecover}>
            {recoveryLabel}
          </Button>
        </div>
      )}
    </section>
  );
}
