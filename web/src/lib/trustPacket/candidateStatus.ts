import { CandidateSkillStatus } from "@/lib/trustPacket/candidates";
import type { CandidateReviewProjection } from "@/lib/trustPacket/candidates";
import { ReadinessStatus } from "@/lib/trustPacket/types";

export interface CandidateViewPrAction {
  show: boolean;
  href: string | null;
}

const VIEW_DRAFT_PR_LABEL = "View draft PR";

export function getCandidateViewPrAction(
  candidate: CandidateReviewProjection
): CandidateViewPrAction {
  const show =
    candidate.candidate_status === CandidateSkillStatus.OPENED &&
    typeof candidate.pr_url === "string" &&
    candidate.pr_url.length > 0;
  return { show, href: show ? candidate.pr_url : null };
}

export const VIEW_DRAFT_PR_BUTTON_LABEL = VIEW_DRAFT_PR_LABEL;

export type CandidateBannerTier = "warning" | "error" | "neutral";

export interface CandidateBannerSpec {
  tier: CandidateBannerTier;
  title: string;
  body: string;
  recoveryLabel: string | null;
}

const BANNER_BY_STATUS: Partial<Record<ReadinessStatus, CandidateBannerSpec>> =
  {
    [ReadinessStatus.STALE]: {
      tier: "neutral",
      title: "Evidence may have drifted",
      body: "This candidate has not been re-detected recently — re-check its source evidence before trusting it.",
      recoveryLabel: "Re-run detection",
    },
    [ReadinessStatus.BLOCKED]: {
      tier: "warning",
      title: "Blocked before review",
      body: "A reviewer-visible blocker must be resolved before this candidate can advance.",
      recoveryLabel: null,
    },
    [ReadinessStatus.SOURCE_CONFLICT]: {
      tier: "warning",
      title: "Sources disagree",
      body: "Approved sources contradict each other — resolve the conflict before merge.",
      recoveryLabel: null,
    },
    [ReadinessStatus.VALIDATION_FAILED]: {
      tier: "error",
      title: "Validation failed",
      body: "Generation reached a terminal failure for this candidate.",
      recoveryLabel: null,
    },
  };

export function getCandidateBannerSpec(
  candidate: CandidateReviewProjection
): CandidateBannerSpec | null {
  return BANNER_BY_STATUS[candidate.status] ?? null;
}

// --- First-run trust scaffolding (DR3 / HANDOFF §15) ---

const SCAFFOLDING_STORAGE_KEY = "skilllayer:candidate-scaffolding-dismissed";

export function isCandidateScaffoldingDismissed(): boolean {
  if (typeof window === "undefined") {
    return true;
  }
  try {
    return window.localStorage.getItem(SCAFFOLDING_STORAGE_KEY) === "1";
  } catch {
    return true;
  }
}

export function dismissCandidateScaffolding(): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(SCAFFOLDING_STORAGE_KEY, "1");
  } catch {
    // Non-fatal: scaffolding simply reappears next visit.
  }
}

export const CANDIDATE_TRUST_TERMS: { term: string; definition: string }[] = [
  {
    term: "grounded",
    definition: "every clause links to approved source evidence",
  },
  {
    term: "similar",
    definition: "overlaps an existing skill — review before merging",
  },
  { term: "stale", definition: "evidence drifted; re-check first" },
  {
    term: "contradictions",
    definition: "approved sources disagree on the policy",
  },
];
