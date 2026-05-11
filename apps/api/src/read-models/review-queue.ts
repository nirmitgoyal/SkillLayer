import {
  downstreamSurfaceLabels,
  type AuthContext,
  type DownstreamSurfaceSummary,
  type ReviewQueueItem,
  type ReviewState,
  type SubmitBlockerCode
} from "../../../../packages/contracts/src/index.js";
import type { LocalJsonStore } from "../store/local-json-store.js";
import type { ReviewPackageRecord, ReviewVersionRecord } from "../store/types.js";

const developerQueueStates = new Set<ReviewState>([
  "updated",
  "dev_draft",
  "changes_requested",
  "stale_after_update",
  "submitted",
  "approved"
]);
const managerQueueStates = new Set<ReviewState>(["submitted", "changes_requested", "approved"]);

const blockerLabels = {
  MissingSavedDraft: "Missing saved developer draft",
  ValidationFailed: "Validation must pass",
  MissingScenarioCoverage: "Scenario coverage incomplete",
  MappingAmbiguous: "Rule mapping needs review",
  MappingUnmapped: "Rule mapping missing",
  StaleContentHash: "Saved draft is stale",
  UnsafeSourceSummary: "Source summary needs sanitized review",
  UnknownReference: "Unknown reference needs review",
  WrongRole: "Different reviewer role required",
  WrongState: "Review is not ready for that action"
} satisfies Record<SubmitBlockerCode, string>;

function hasRole(auth: AuthContext, role: AuthContext["roles"][number]): boolean {
  return auth.roles.includes(role);
}

function canSeeReview(auth: AuthContext, state: ReviewState): boolean {
  if (hasRole(auth, "admin")) {
    return true;
  }

  return (hasRole(auth, "dev") && developerQueueStates.has(state)) || (hasRole(auth, "manager") && managerQueueStates.has(state));
}

function roleActionFor(auth: AuthContext, state: ReviewState): ReviewQueueItem["roleAction"] {
  if (hasRole(auth, "admin")) {
    return "manage_roles";
  }

  if (state === "approved") {
    return "inspect_submitted";
  }

  if (hasRole(auth, "dev") && developerQueueStates.has(state)) {
    return "edit_draft";
  }

  return "inspect_submitted";
}

function downstreamSurfacesFor(review: ReviewPackageRecord): DownstreamSurfaceSummary[] {
  return [
    {
      id: "chat_surface",
      label: downstreamSurfaceLabels.chat_surface,
      coverage: review.packageSnapshot.coverage.chat_surface
    },
    {
      id: "voice_surface",
      label: downstreamSurfaceLabels.voice_surface,
      coverage: review.packageSnapshot.coverage.voice_surface
    }
  ];
}

function knownBlockerCodes(version: ReviewVersionRecord | undefined): SubmitBlockerCode[] {
  const codes = new Set<SubmitBlockerCode>();

  for (const code of version?.validationSnapshot.blockerCodes ?? []) {
    if (code in blockerLabels) {
      codes.add(code as SubmitBlockerCode);
    }
  }

  return [...codes];
}

function blockerSummaryFor(review: ReviewPackageRecord, version: ReviewVersionRecord | undefined): string {
  if (review.state === "submitted") {
    return "Ready for manager review";
  }
  if (review.state === "changes_requested") {
    return "Changes requested";
  }
  if (review.state === "approved") {
    return "Approved for local artifact export";
  }

  const blockers = new Set<SubmitBlockerCode>(knownBlockerCodes(version));

  if (Object.values(review.packageSnapshot.coverage).some((coverage) => coverage === "incomplete")) {
    blockers.add("MissingScenarioCoverage");
  }

  if (review.packageSnapshot.mapping.state === "ambiguous") {
    blockers.add("MappingAmbiguous");
  }

  if (review.packageSnapshot.mapping.state === "unmapped") {
    blockers.add("MappingUnmapped");
  }

  if (blockers.size === 0) {
    return "No blocking issues";
  }

  return [...blockers].map((code) => blockerLabels[code]).join("; ");
}

function byUpdatedAtDescending(left: ReviewQueueItem, right: ReviewQueueItem): number {
  return right.updatedAt.localeCompare(left.updatedAt) || left.reviewId.localeCompare(right.reviewId);
}

export async function buildReviewQueue(store: LocalJsonStore, auth: AuthContext): Promise<ReviewQueueItem[]> {
  const reviews = (await store.listReviews(auth.orgId)).filter((review) => canSeeReview(auth, review.state));
  const rows = await Promise.all(
    reviews.map(async (review) => {
      const version = await store.getVersion(review.currentVersionId);

      return {
        reviewId: review.reviewId,
        folderLabel: "Lead_Qualification_Skill",
        state: review.state,
        blockerSummary: blockerSummaryFor(review, version),
        updatedAt: review.updatedAt,
        roleAction: roleActionFor(auth, review.state),
        downstreamSurfaces: downstreamSurfacesFor(review)
      } satisfies ReviewQueueItem;
    })
  );

  return rows.sort(byUpdatedAtDescending);
}
