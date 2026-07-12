import { ReadinessStatus } from "@/lib/trustPacket/types";
import type {
  OpenPrAction,
  TrustPacketLifecycleProjection,
  TrustPacketProjection,
  TrustPacketProjectionResponse,
  TrustPacketSkillIndexItem,
} from "@/lib/trustPacket/types";

interface ReadinessMeta {
  label: string;
  description: string;
  className: string;
}

const VIEW_SKILL_DISABLED_REASON =
  "View skill is available when the skill is ready.";
const VIEW_SKILL_ENABLED_REASON = "Opens the merged skill directory on GitHub.";

const READINESS_META: Record<ReadinessStatus, ReadinessMeta> = {
  [ReadinessStatus.PERMISSION_DENIED]: {
    label: "Permission denied",
    description:
      "GitHub permission is denied, so the reviewer projection cannot open the PR.",
    className: "border-status-error-02 bg-status-error-00 text-status-error-05",
  },
  [ReadinessStatus.VALIDATION_FAILED]: {
    label: "Validation failed",
    description:
      "Trust-packet validation or exact-head checks failed and need review.",
    className: "border-status-error-02 bg-status-error-00 text-status-error-05",
  },
  [ReadinessStatus.NEEDS_SOURCE]: {
    label: "needs source",
    description:
      "One or more claims or tests need approved source evidence before review.",
    className:
      "border-status-warning-02 bg-status-warning-00 text-status-warning-05",
  },
  [ReadinessStatus.SOURCE_CONFLICT]: {
    label: "Source conflict",
    description:
      "Approved sources disagree and the trust packet needs source resolution.",
    className:
      "border-status-warning-02 bg-status-warning-00 text-status-warning-05",
  },
  [ReadinessStatus.BLOCKED]: {
    label: "Blocked",
    description: "Reviewer-visible blockers must be resolved before merge.",
    className:
      "border-status-warning-02 bg-status-warning-00 text-status-warning-05",
  },
  [ReadinessStatus.STALE]: {
    label: "Stale",
    description:
      "The projection or GitHub validation is stale for the current PR state.",
    className: "border-border-02 bg-background-tint-02 text-text-03",
  },
  [ReadinessStatus.CI_PENDING]: {
    label: "CI pending",
    description: "GitHub exact-head validation is still running.",
    className: "border-status-info-02 bg-status-info-00 text-status-info-05",
  },
  [ReadinessStatus.GENERATION_IN_PROGRESS]: {
    label: "Generation in progress",
    description: "Draft trust-packet generation is still in progress.",
    className: "border-status-info-02 bg-status-info-00 text-status-info-05",
  },
  [ReadinessStatus.DRAFT]: {
    label: "Draft",
    description: "The trust packet is not ready for reviewer approval yet.",
    className: "border-border-02 bg-background-tint-02 text-text-03",
  },
  [ReadinessStatus.READY]: {
    label: "Ready",
    description:
      "The backend projection reports a fresh, exact-head validated trust packet.",
    className:
      "border-status-success-02 bg-status-success-00 text-status-success-05",
  },
};

const REVIEWER_DATE_TIME_FORMATTER = new Intl.DateTimeFormat("en-US", {
  timeZone: "UTC",
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "numeric",
  minute: "2-digit",
  hour12: true,
  timeZoneName: "short",
});

export function getReadinessMeta(status: ReadinessStatus): ReadinessMeta {
  return READINESS_META[status];
}

export function formatBlockerLabel(blockerCount: number): string {
  return `${blockerCount} ${blockerCount === 1 ? "blocker" : "blockers"}`;
}

export function skillSlugToDisplayName(skillSlug: string): string {
  return `/${skillSlug}`;
}

// A skill in one of these readiness states is still progressing on its own —
// generation queued/running, a draft awaiting its PR ("PR not opened"), or
// GitHub CI validating the head. The reviewer surface keeps polling while any
// skill is non-terminal and stops once everything settles, so we never poll
// indefinitely. All other states (ready, plus the error/needs-review states)
// require a human or external action and will not advance on their own.
const NON_TERMINAL_READINESS: ReadonlySet<ReadinessStatus> = new Set([
  ReadinessStatus.GENERATION_IN_PROGRESS,
  ReadinessStatus.DRAFT,
  ReadinessStatus.CI_PENDING,
]);

export function isNonTerminalReadiness(status: ReadinessStatus): boolean {
  return NON_TERMINAL_READINESS.has(status);
}

export function hasNonTerminalSkill(
  skills: readonly TrustPacketSkillIndexItem[]
): boolean {
  return skills.some((skill) => isNonTerminalReadiness(skill.readiness));
}

export function filterTrustPacketSkills(
  skills: TrustPacketSkillIndexItem[],
  query: string
): TrustPacketSkillIndexItem[] {
  const normalizedQuery = query.trim().toLowerCase();

  if (!normalizedQuery) {
    return skills;
  }

  return skills.filter((skill) =>
    skillSlugToDisplayName(skill.skill_slug)
      .toLowerCase()
      .includes(normalizedQuery)
  );
}

export function formatDateTimeForReviewer(
  value: string | number | Date
): string {
  return REVIEWER_DATE_TIME_FORMATTER.format(new Date(value));
}

export function getOpenPrAction(
  projection: TrustPacketProjection
): OpenPrAction {
  if (projection.readiness === ReadinessStatus.READY) {
    return {
      enabled: true,
      href: projection.pr.skill_directory_url,
      label: "View skill",
      reason: VIEW_SKILL_ENABLED_REASON,
    };
  }

  return {
    enabled: false,
    href: null,
    label: "View skill",
    reason: VIEW_SKILL_DISABLED_REASON,
  };
}

export function isLifecycleProjection(
  projection: TrustPacketProjectionResponse
): projection is TrustPacketLifecycleProjection {
  return projection.projection_kind === "lifecycle";
}

export { trustPacketSkillApiPath } from "@/lib/trustPacket/svc";
