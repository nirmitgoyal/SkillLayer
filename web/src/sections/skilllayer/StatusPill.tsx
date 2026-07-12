import { Text } from "@opal/components";
import { cn } from "@opal/utils";

import { getReadinessMeta } from "@/lib/trustPacket/status";
import { ReadinessStatus } from "@/lib/trustPacket/types";
import type { GitHubPublishState } from "@/lib/trustPacket/types";

interface StatusPillProps {
  status: ReadinessStatus;
  publishState?: GitHubPublishState | null;
  className?: string;
}

const MERGED_PILL_META = {
  label: "Ready to use",
  description:
    "The underlying skill PR is merged on GitHub, so this skill is ready to use.",
  className:
    "border-status-success-02 bg-status-success-00 text-status-success-05",
} as const;

export default function StatusPill({
  status,
  publishState,
  className,
}: StatusPillProps) {
  // A merged PR only reads "Ready to use" when the skill's readiness is actually
  // READY (bug_009). Merged + a failure/blocker readiness (e.g. validation_failed)
  // must show the real readiness — never mask a failed skill as ready on the
  // approval surface (ISSUE-002).
  const meta =
    publishState === "pr_merged" && status === ReadinessStatus.READY
      ? MERGED_PILL_META
      : getReadinessMeta(status);

  return (
    <span
      title={meta.description}
      className={cn(
        "inline-flex max-w-full items-center rounded-04 border px-2 py-0.5",
        meta.className,
        className
      )}
    >
      <Text font="secondary-action" color="inherit">
        {meta.label}
      </Text>
    </span>
  );
}
